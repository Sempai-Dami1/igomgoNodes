export default function ({ parentElement, data, setTriggerValue }) {
  const viewport = parentElement.querySelector(".viewport");
  const scene = viewport.querySelector(".scene");
  scene.replaceChildren();
  const controller = new AbortController();
  const listen = (element, name, handler) =>
    element.addEventListener(name, handler, { signal: controller.signal });
  const make = (tag, className, parent) => {
    const element = document.createElement(tag);
    element.className = className;
    parent.append(element);
    return element;
  };
  const svg = (tag, className, parent) => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    element.setAttribute("class", className);
    parent.append(element);
    return element;
  };
  const send = (kind, detail) => setTriggerValue("action", { kind, ...detail });
  const wires = svg("svg", "wires", scene);
  const cards = new Map();
  const ports = new WeakMap();
  const offsetX = 24 - Math.min(0, ...data.nodes.map(node => node.x));
  const offsetY = 24 - Math.min(0, ...data.nodes.map(node => node.y));
  let scale = Number(viewport.dataset.scale ?? 1);
  let gesture;
  let armed;
  let suppressClick = false;

  function arm(port) {
    armed?.button.setAttribute("aria-pressed", "false");
    armed?.button.closest(".node").classList.toggle("active", armed.node.selected);
    armed = port;
    armed?.button.setAttribute("aria-pressed", "true");
    armed?.button.closest(".node").classList.add("active");
  }

  function connect(source, target) {
    arm(undefined);
    send("connect", {
      source: source.node.id, output: source.name,
      target: target.node.id, input: target.name,
    });
  }

  function point(x, y) {
    const rect = scene.getBoundingClientRect();
    return [(x - rect.left) / scale, (y - rect.top) / scale];
  }

  function anchor(port) {
    const rect = port.bubble.getBoundingClientRect();
    return point(rect.left + rect.width / 2, rect.top + rect.height / 2);
  }

  function draw(path, [x, y], [endX, endY]) {
    const bend = Math.max(36, Math.abs(endX - x) / 2);
    path.setAttribute("d", `M ${x} ${y} C ${x + bend} ${y}, ${endX - bend} ${endY}, ${endX} ${endY}`);
  }

  function start(event, details) {
    if (!event.isPrimary || event.button !== 0) return;
    suppressClick = false;
    gesture = { ...details, pointerId: event.pointerId, x: event.clientX, y: event.clientY };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  for (const node of data.nodes) {
    const card = make("article", "node", scene);
    card.classList.toggle("active", node.selected);
    card.style.left = `${node.x + offsetX}px`;
    card.style.top = `${node.y + offsetY}px`;
    const heading = make("button", "heading", card);
    heading.type = "button";
    if (node.background) {
      make("span", "icon", heading).style.backgroundImage = node.background;
    }
    heading.append(`${node.icon} ${node.title}`.trim());
    listen(heading, "pointerdown", event => {
      arm(undefined);
      start(event, { card, node });
    });
    listen(heading, "click", () => {
      if (!suppressClick) send("node", { id: node.id });
    });

    const groups = {};
    for (const [direction, names] of [["input", node.inputs], ["output", node.outputs]]) {
      const group = make("div", `ports ports-${direction}`, card);
      if (direction === "input") card.insertBefore(group, heading);
      groups[direction] = new Map();
      for (const name of names) {
        const button = make("button", `port ${direction}`, group);
        button.type = "button";
        button.setAttribute("aria-label", `${node.title} ${direction} ${name}`);
        const bubble = make("span", "bubble", button);
        make("span", "port-name", button).textContent = name;
        const port = { node, direction, name, button, bubble };
        const file = node.files.find(item => item.direction === direction && item.port === name);
        if (file) {
          button.title = file.label;
          button.classList.add("file-port");
          button.setAttribute("aria-label", `${node.title} ${name}: ${file.label}`);
        }
        const openFile = () => send("file", { node: node.id, direction, port: name });
        ports.set(button, port);
        groups[direction].set(name, port);
        if (direction === "output") {
          button.setAttribute("aria-pressed", "false");
          listen(button, "pointerdown", event => start(event, { port }));
          listen(button, "click", event => {
            if (suppressClick && event.detail !== 0) return;
            if (file && !event.ctrlKey && !event.metaKey) {
              arm(undefined);
              openFile();
            } else {
              arm(armed === port ? undefined : port);
            }
          });
          if (file) {
            const wire = make("button", "wire-port", group);
            wire.type = "button";
            wire.textContent = "Connect";
            wire.setAttribute("aria-label", `Connect ${node.title} ${name}`);
            listen(wire, "click", () => arm(armed === port ? undefined : port));
          }
        } else {
          listen(button, "click", () => {
            if (armed) connect(armed, port);
            else if (file) openFile();
          });
        }
      }
    }
    cards.set(node.id, { card, ...groups });
  }

  const edgePaths = data.edges.flatMap(edge => {
    const source = cards.get(edge.src_node).output.get(edge.src_port);
    const target = cards.get(edge.dst_node).input.get(edge.dst_port);
    if (!source || !target) return [];
    const hit = svg("path", "hit", wires);
    hit.setAttribute("tabindex", "0");
    hit.setAttribute("role", "button");
    hit.setAttribute("aria-label",
      `${source.node.title} ${source.name} to ${target.node.title} ${target.name}`);
    const select = () => send("edge", { id: edge.edge_id });
    listen(hit, "click", select);
    listen(hit, "keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        select();
      }
    });
    const line = svg("path", "wire", wires);
    line.classList.toggle("selected", edge.selected);
    line.classList.toggle("feedback", edge.feedback);
    return [{ source, target, hit, line }];
  });
  const preview = svg("path", "wire preview", wires);

  function redraw() {
    for (const { source, target, hit, line } of edgePaths) {
      const from = anchor(source);
      const to = anchor(target);
      if (source.node.id === target.node.id) {
        const card = cards.get(source.node.id).card;
        const rect = card.getBoundingClientRect();
        const [left, bottom] = point(rect.left - 16, rect.bottom + 18);
        const [right] = point(rect.right + 16, rect.bottom);
        const d = `M ${from[0]} ${from[1]} H ${right} V ${bottom} H ${left} V ${to[1]} H ${to[0]}`;
        hit.setAttribute("d", d);
        line.setAttribute("d", d);
      } else {
        draw(hit, from, to);
        draw(line, from, to);
      }
    }
  }

  function resize() {
    let width = Math.ceil(viewport.clientWidth / scale);
    let height = Math.ceil(viewport.clientHeight / scale);
    for (const { card } of cards.values()) {
      width = Math.max(width, card.offsetLeft + card.offsetWidth + 48);
      height = Math.max(height, card.offsetTop + card.offsetHeight + 32);
    }
    scene.style.zoom = scale;
    scene.style.width = `${width}px`;
    scene.style.height = `${height}px`;
    redraw();
  }

  listen(scene, "pointermove", event => {
    if (gesture?.pointerId !== event.pointerId) return;
    const dx = (event.clientX - gesture.x) / scale;
    const dy = (event.clientY - gesture.y) / scale;
    if (!gesture.dragging && Math.hypot(dx, dy) * scale < 5) return;
    gesture.dragging = true;
    if (gesture.port) {
      arm(gesture.port);
      draw(preview, anchor(gesture.port), point(event.clientX, event.clientY));
    } else {
      gesture.card.style.transform = `translate(${dx}px, ${dy}px)`;
      redraw();
    }
  });

  function finish(event, canceled) {
    if (gesture?.pointerId !== event.pointerId) return;
    const { dragging, port, card, node, x, y } = gesture;
    gesture = undefined;
    if (!dragging) return;
    suppressClick = true;
    preview.removeAttribute("d");
    if (port) {
      // Pointer capture keeps events flowing while the pointer crosses the canvas.
      const hovered = scene.getRootNode().elementFromPoint(event.clientX, event.clientY);
      const target = ports.get(hovered?.closest(".port"));
      if (!canceled && target?.direction === "input") connect(port, target);
      else arm(undefined);
    } else if (canceled) {
      card.style.transform = "";
      redraw();
    } else {
      send("move", { node: node.id, position: {
        x: node.x + (event.clientX - x) / scale,
        y: node.y + (event.clientY - y) / scale,
      } });
    }
  }
  listen(scene, "pointerup", event => finish(event, false));
  listen(scene, "pointercancel", event => finish(event, true));
  listen(scene, "keydown", event => {
    if (event.key === "Escape") arm(undefined);
  });
  listen(scene, "click", event => {
    if (event.target === scene) arm(undefined);
  });
  for (const button of parentElement.querySelectorAll("[data-zoom]")) {
    listen(button, "click", () => {
      if (button.dataset.zoom === "fit") {
        let width = 1;
        let height = 1;
        for (const { card } of cards.values()) {
          width = Math.max(width, card.offsetLeft + card.offsetWidth + 48);
          height = Math.max(height, card.offsetTop + card.offsetHeight + 32);
        }
        scale = Math.min(1, viewport.clientWidth / width, viewport.clientHeight / height);
      } else {
        const factor = button.dataset.zoom === "in" ? 1.25 : 0.8;
        scale = Math.min(2, Math.max(0.25, scale * factor));
      }
      viewport.dataset.scale = scale;
      resize();
      if (button.dataset.zoom === "fit") viewport.scrollTo(0, 0);
    });
  }
  const observer = new ResizeObserver(resize);
  observer.observe(viewport);
  for (const { card } of cards.values()) observer.observe(card);
  resize();
  return () => {
    controller.abort();
    observer.disconnect();
  };
}
