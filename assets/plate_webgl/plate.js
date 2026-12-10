import * as THREE from './three.module.min.js';

window.plateStatus = { phase: 'starting', revision: 0 };

try {
    createPlate();
} catch (error) {
    window.plateStatus = { phase: 'failed', message: String(error) };
}

function createPlate() {
    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setClearColor(0, 0);
    renderer.setPixelRatio(window.devicePixelRatio);
    renderer.domElement.addEventListener('webglcontextlost', () => {
        window.plateStatus = { phase: 'failed', message: 'The WebGL context was lost.' };
    });
    document.body.prepend(renderer.domElement);
    const gl = renderer.getContext();
    const debug = gl.getExtension('WEBGL_debug_renderer_info');
    const gpu = debug ? gl.getParameter(debug.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    const labels = document.getElementById('labels');
    const setAreaOverlay = createAreaOverlay(document.getElementById('area-overlay'));
    const scene = new THREE.Scene();
    const camera = new THREE.OrthographicCamera();
    const entries = new Map();
    let visible = [];
    let revision = 0;
    let view = null;
    let width = 0;
    let height = 0;
    let bedGroup = null;
    let bedRevision = null;
    let bedTriangles = 0;
    const supportPlanes = new THREE.Group();
    const contactPositions = new THREE.BufferGeometry();
    const marker = new THREE.ShaderMaterial({
        depthTest: false, depthWrite: false, transparent: true,
        uniforms: { size: { value: 10 } },
        vertexShader: `uniform float size;
            void main() {
                gl_PointSize = size;
                gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
            }`,
        fragmentShader: `void main() {
            float radius = length(gl_PointCoord - .5);
            if (radius > .5) discard;
            gl_FragColor = radius > .36 ? vec4(.98, .98, .98, 1.) : vec4(.76, .15, .51, 1.);
        }`
    });
    const contacts = new THREE.Points(contactPositions, marker);
    contacts.frustumCulled = false;
    contacts.renderOrder = 10;
    const hover = document.createElement('span');
    hover.style.cssText = 'position:absolute;width:16px;height:16px;border:2px solid #f2a900;border-radius:50%;box-sizing:border-box;transform:translate(-50%,-50%);pointer-events:none';
    document.body.append(hover);
    scene.add(supportPlanes, contacts);
    let previousSupport = '';
    let toolpaths = [];
    const toolpathReference = new THREE.Group();
    scene.add(toolpathReference);
    const toolpathLabels = document.createElement('div');
    labels.after(toolpathLabels);
    let referenceKey = '';
    const footprints = new THREE.Group();
    scene.add(footprints);
    const placementLabels = document.createElement('div');
    labels.after(placementLabels);
    let placementKey = '';

    function updatePlacement() {
        if (!view.placement) return;
        const key = JSON.stringify(view.placement);
        if (key !== placementKey) {
            placementKey = key;
            for (const object of [...footprints.children]) {
                footprints.remove(object);
                object.geometry.dispose();
                object.material.dispose();
            }
            placementLabels.replaceChildren();
            view.placement.forEach(({ box, rings, color, border, label }, index) => {
                const style = { depthTest: false, depthWrite: false };
                let geometry;
                let x = 0;
                let y = 0;
                let w = 0;
                let h = 0;
                if (box) {
                    [x, y, w, h] = box;
                    geometry = new THREE.PlaneGeometry(w, h);
                } else {
                    const vec = ring => ring.map(([x, y]) => new THREE.Vector2(x, y));
                    const shape = new THREE.Shape(vec(rings[0]));
                    shape.holes = rings.slice(1).map(ring => new THREE.Path(vec(ring)));
                    geometry = new THREE.ShapeGeometry(shape);
                }
                const fill = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({ color, ...style }));
                fill.position.set(x + w / 2, y + h / 2, 0);
                fill.renderOrder = 2 * index;
                footprints.add(fill);
                if (border) {
                    const edge = new THREE.LineSegments(new THREE.EdgesGeometry(geometry),
                        new THREE.LineBasicMaterial({ color: border, ...style }));
                    edge.position.copy(fill.position);
                    edge.renderOrder = fill.renderOrder + 1;
                    footprints.add(edge);
                }
                if (label !== undefined) {
                    const text = document.createElement('span');
                    text.style.cssText = 'position:absolute;color:#fafafa;font:12px "Segoe UI",sans-serif;pointer-events:none';
                    text.textContent = label;
                    text.anchor = new THREE.Vector3(x, y + h, 0);
                    placementLabels.append(text);
                }
            });
        }
        for (const text of placementLabels.children) {
            const point = text.anchor.clone().project(camera);
            text.style.left = `${(point.x + 1) * width / 2 + 2}px`;
            text.style.top = `${(1 - point.y) * height / 2 + 2}px`;
        }
    }

    function updateSupport() {
        const support = view.support;
        const bottom = support?.bottom ?? false;
        if (bedGroup) bedGroup.visible = !support?.look;
        visible.forEach((part, index) => {
            const band = support?.bands[index];
            if (part.label) part.label.hidden = bottom;
            for (const mesh of part.group.children) {
                mesh.visible = !bottom || (!!band && !mesh.userData.support);
                mesh.material.uniforms.clip.value = !!band;
                if (band) mesh.material.uniforms.band.value.fromArray(band);
                if (support) mesh.material.uniforms.bandColor.value.set(support.color);
            }
        });
        supportPlanes.visible = bottom;
        contacts.visible = !!support;
        if (support) marker.uniforms.size.value = 10 * support.markerScale;
        const key = JSON.stringify([support?.planes, support?.contacts]);
        if (key !== previousSupport) {
            previousSupport = key;
            for (const plane of [...supportPlanes.children]) {
                supportPlanes.remove(plane);
                plane.geometry.dispose();
                plane.material.dispose();
            }
            if (support) {
                for (const corners of support.planes) {
                    const geometry = new THREE.BufferGeometry();
                    geometry.setAttribute('position', new THREE.Float32BufferAttribute(corners.flat(), 3));
                    geometry.setIndex([0, 1, 2, 0, 2, 3]);
                    const plane = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
                        color: support.color, opacity: .18, transparent: true,
                        side: THREE.DoubleSide, depthWrite: false
                    }));
                    supportPlanes.add(plane);
                }
            }
            contactPositions.dispose();
            contactPositions.setAttribute('position', new THREE.Float32BufferAttribute(support?.contacts.flat() ?? [], 3));
        }
    }

    function drawContactHover() {
        let nearest = null;
        let distance = 6;
        if (view.support?.pointer) {
            const [px, py] = view.support.pointer;
            const point = new THREE.Vector3();
            for (const contact of view.support.contacts) {
                point.fromArray(contact).project(camera);
                const x = (point.x + 1) * width / 2;
                const y = (1 - point.y) * height / 2;
                const delta = Math.hypot(x - px, y - py);
                if (delta <= distance) {
                    distance = delta;
                    nearest = [x, y];
                }
            }
        }
        hover.hidden = nearest === null;
        if (nearest) {
            hover.style.left = `${nearest[0]}px`;
            hover.style.top = `${nearest[1]}px`;
        }
    }

    function drawToolpathReference({ reference, scaleBar }) {
        const key = JSON.stringify(reference ?? scaleBar);
        if (key !== referenceKey) {
            referenceKey = key;
            for (const line of [...toolpathReference.children]) {
                toolpathReference.remove(line);
                line.geometry.dispose();
                line.material.dispose();
            }
            toolpathLabels.replaceChildren();
            if (reference) {
                const [x0, y0, x1, y1, z0, z1, color, textColor] = reference;
                const origin = new THREE.Vector3(x0, y0, z0);
                const x = new THREE.Vector3(x1, y0, z0);
                const y = new THREE.Vector3(x0, y1, z0);
                const z = new THREE.Vector3(x0, y0, z1);
                const far = new THREE.Vector3(x1, y1, z0);
                const base = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints([origin, x, far, y]),
                    new THREE.LineBasicMaterial({ color }));
                const vertical = new THREE.Line(new THREE.BufferGeometry().setFromPoints([origin, z]),
                    new THREE.LineDashedMaterial({ color, dashSize: (z1 - z0) / 20, gapSize: (z1 - z0) / 30 }));
                if (z1 > z0) toolpathReference.add(vertical.computeLineDistances());
                else {
                    vertical.geometry.dispose();
                    vertical.material.dispose();
                }
                toolpathReference.add(base);
                [[x, 'X'], [y, 'Y'], [z, 'Z']].forEach(([anchor, name]) => {
                    const text = document.createElement('span');
                    text.style.cssText = `position:absolute;color:${textColor};font:12px "Segoe UI",sans-serif`;
                    text.textContent = name;
                    text.anchor = anchor;
                    toolpathLabels.append(text);
                });
            } else if (scaleBar) {
                const [length, margin, color] = scaleBar;
                const scale = document.createElement('span');
                scale.style.cssText = `position:absolute;left:${margin}px;bottom:9px;color:${color};border-bottom:1px solid;font:12px "Segoe UI",sans-serif;white-space:nowrap`;
                scale.textContent = `${length} mm`;
                toolpathLabels.append(scale);
            }
        }
        for (const text of toolpathLabels.children) {
            if (text.anchor) {
                const point = text.anchor.clone().project(camera);
                text.style.left = `${(point.x + 1) * width / 2 + 4}px`;
                text.style.top = `${(1 - point.y) * height / 2 + 4}px`;
            } else if (scaleBar) {
                text.style.width = `${view.scale * scaleBar[0]}px`;
            }
        }
    }

    function drawFrame() {
        if (!view) return;
        const nextWidth = window.innerWidth;
        const nextHeight = window.innerHeight;
        if (width !== nextWidth || height !== nextHeight) {
            width = nextWidth;
            height = nextHeight;
            renderer.setSize(width, height);
        }
        const halfWidth = width / (2 * view.scale);
        const halfHeight = height / (2 * view.scale);
        camera.left = -halfWidth;
        camera.right = halfWidth;
        camera.top = halfHeight;
        camera.bottom = -halfHeight;
        camera.near = 0.01;
        camera.far = 2 * view.distance;
        camera.position.fromArray(view.focus).addScaledVector(new THREE.Vector3(...view.toward), view.distance);
        camera.up.fromArray(view.up);
        camera.lookAt(...view.focus);
        camera.updateProjectionMatrix();
        camera.updateMatrixWorld();
        updateSupport();
        updatePlacement();
        if (view.toolpaths) {
            drawToolpathReference(view.toolpaths);
            const { layer, cumulative } = view.toolpaths;
            for (const { ends, older, selected } of toolpaths) {
                const index = Math.min(layer, ends.length - 2);
                older.geometry.setDrawRange(0, cumulative ? 2 * ends[index] : 0);
                selected.geometry.setDrawRange(2 * ends[index], 2 * (ends[index + 1] - ends[index]));
            }
        }
        renderer.render(scene, camera);
        drawContactHover();
        for (const part of visible) {
            if (!part.label) continue;
            const point = part.anchor.clone().project(camera);
            part.label.style.left = `${(point.x + 1) * width / 2}px`;
            part.label.style.top = `${(1 - point.y) * height / 2}px`;
        }
        if (window.plateStatus.phase === 'drawing') {
            window.plateStatus = { phase: 'ready', revision };
        }
    }

    async function loadMesh(id) {
        const response = await fetch(`mesh/${id}`);
        if (!response.ok) throw new Error('Unable to read build plate geometry.');
        const data = await response.arrayBuffer();
        const header = new DataView(data);
        const chunks = [];
        let offset = 4;
        for (let index = 0; index < header.getUint32(0, true); index++) {
            const vertices = header.getUint32(offset, true);
            const indices = header.getUint32(offset + 4, true);
            const support = header.getUint32(offset + 8, true);
            offset += 12;
            const positions = new Float32Array(data, offset, vertices * 3);
            offset += positions.byteLength;
            const faces = new Uint32Array(data, offset, indices);
            offset += faces.byteLength;
            const geometry = new THREE.BufferGeometry();
            geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3));
            geometry.setIndex(new THREE.BufferAttribute(faces, 1));
            geometry.computeBoundingSphere();
            chunks.push({ geometry, support });
        }
        return chunks;
    }

    function material(color) {
        return new THREE.ShaderMaterial({
            side: THREE.DoubleSide,
            uniforms: { tint: { value: new THREE.Color(color) }, clip: { value: false },
                band: { value: new THREE.Vector2() }, bandColor: { value: new THREE.Color() } },
            vertexShader: `
                varying vec3 surface;
                varying float worldZ;
                void main() {
                    vec4 eye = modelViewMatrix * vec4(position, 1.0);
                    surface = eye.xyz;
                    worldZ = (modelMatrix * vec4(position, 1.0)).z;
                    gl_Position = projectionMatrix * eye;
                }`,
            fragmentShader: `
                varying vec3 surface;
                varying float worldZ;
                uniform vec3 tint;
                uniform bool clip;
                uniform vec2 band;
                uniform vec3 bandColor;
                void main() {
                    vec3 normal = normalize(cross(dFdx(surface), dFdy(surface)));
                    if (clip && (worldZ < band.x || worldZ > band.y)) discard;
                    float light = abs(dot(normal, normalize(vec3(-0.25, 0.48, 0.84))));
                    gl_FragColor = vec4((clip ? bandColor : tint) * (0.55 + 0.65 * light), 1.0);
                    #include <colorspace_fragment>
                }`
        });
    }

    function updateBed(bed) {
        if (bedRevision === bed.revision) return;
        if (bedGroup) {
            scene.remove(bedGroup);
            for (const object of bedGroup.children) {
                object.geometry.dispose();
                object.material.dispose();
            }
        }
        bedRevision = bed.revision;
        bedTriangles = 0;
        bedGroup = new THREE.Group();
        scene.add(bedGroup);
        scene.background = new THREE.Color(bed.background);
        const lineStyle = { depthTest: false, depthWrite: false };

        function addLines(points, color, order, segmented = false) {
            if (points.length < 2) return;
            const geometry = new THREE.BufferGeometry();
            geometry.setAttribute('position', new THREE.Float32BufferAttribute(
                points.flatMap(([x, y]) => [x, y, 0]), 3));
            const material = new THREE.LineBasicMaterial({ color, ...lineStyle });
            const line = segmented ? new THREE.LineSegments(geometry, material) : new THREE.LineLoop(geometry, material);
            line.renderOrder = order;
            bedGroup.add(line);
        }

        const vec = points => points.map(([x, y]) => new THREE.Vector2(x, y));
        for (const region of bed.regions) {
            const shape = new THREE.Shape(vec(region.outline));
            shape.holes = region.holes.map(points => new THREE.Path(vec(points)));
            const geometry = new THREE.ShapeGeometry(shape);
            const surface = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
                color: bed.floor, side: THREE.DoubleSide, ...lineStyle
            }));
            surface.renderOrder = -4;
            surface.frustumCulled = false;
            bedTriangles += geometry.index.count / 3;
            bedGroup.add(surface);
            addLines(region.outline, bed.border, -2);
            for (const hole of region.holes) addLines(hole, bed.border, -2);
        }
        addLines(bed.grid, bed.gridColor, -3, true);
        for (const parcel of bed.parcels) addLines(parcel.points, parcel.color, -1);
    }

    async function setScene(parts, bed, incomingRevision) {
        revision = incomingRevision;
        window.plateStatus = { phase: 'loading', revision };
        const ids = new Set(parts.map(part => part.mesh));
        try {
            for (const id of ids) {
                if (!entries.has(id)) entries.set(id, loadMesh(id));
            }
            const loaded = await Promise.all(parts.map(part => entries.get(part.mesh)));
            if (revision !== incomingRevision) return;
            updateBed(bed);
            for (const part of visible) {
                scene.remove(part.group);
                part.group.children.forEach(mesh => mesh.material.dispose());
            }
            labels.replaceChildren();
            visible = parts.map((part, index) => {
                const group = new THREE.Group();
                group.position.fromArray(part.origin);
                for (const chunk of loaded[index]) {
                    const mesh = new THREE.Mesh(chunk.geometry, material(chunk.support ? part.supportColor : part.color));
                    mesh.userData.support = chunk.support;
                    group.add(mesh);
                }
                scene.add(group);
                const label = part.label === null ? null : document.createElement('span');
                if (label) {
                    label.textContent = part.label;
                    labels.append(label);
                }
                return { group, label, anchor: new THREE.Vector3(...part.anchor) };
            });
            for (const id of entries.keys()) {
                if (!ids.has(id)) {
                    entries.get(id).then(chunks => chunks.forEach(chunk => chunk.geometry.dispose())).catch(() => {});
                    entries.delete(id);
                }
            }
            window.plateStatus = { phase: 'drawing', revision };
            drawFrame();
        } catch (error) {
            if (revision === incomingRevision) {
                window.plateStatus = { phase: 'failed', message: String(error) };
            }
        }
    }

    async function setToolpaths(paths, incomingRevision) {
        revision = incomingRevision;
        window.plateStatus = { phase: 'loading', revision };
        try {
            const response = await fetch(`mesh/${paths.mesh}`);
            if (!response.ok) throw new Error('Unable to read print toolpaths.');
            const data = await response.arrayBuffer();
            if (revision !== incomingRevision) return;
            for (const { older, selected } of toolpaths) {
                scene.remove(older, selected);
                older.geometry.dispose();
                selected.geometry.dispose();
                older.material.dispose();
                selected.material.dispose();
            }
            let offset = 0;
            toolpaths = paths.colors.map(color => {
                const ends = new Uint32Array(data, offset, paths.layers + 1);
                offset += ends.byteLength;
                const points = new Float32Array(data, offset, 6 * ends[paths.layers]);
                offset += points.byteLength;
                const position = new THREE.BufferAttribute(points, 3);
                function lines(opacity, order) {
                    const geometry = new THREE.BufferGeometry();
                    geometry.setAttribute('position', position);
                    const material = new THREE.LineBasicMaterial({
                        color, opacity, transparent: true, depthTest: false, depthWrite: false
                    });
                    const lines = new THREE.LineSegments(geometry, material);
                    lines.frustumCulled = false;
                    lines.renderOrder = order;
                    scene.add(lines);
                    return lines;
                }
                return { ends, older: lines(.41, 1), selected: lines(1, 2) };
            });
            window.plateStatus = { phase: 'drawing', revision };
            drawFrame();
        } catch (error) {
            if (revision === incomingRevision) window.plateStatus = { phase: 'failed', message: String(error) };
        }
    }

    window.plate = {
        setScene, setToolpaths, setAreaOverlay,
        setCamera(nextView) {
            view = nextView;
            drawFrame();
        },
        stats() {
            return {
                gpu, triangles: renderer.info.render.triangles - (bedGroup?.visible ? bedTriangles : 0),
                geometries: renderer.info.memory.geometries, bedTriangles,
                support: view?.support !== null && view?.support !== undefined,
                bottom: view?.support?.bottom ?? false, contacts: view?.support?.contacts.length ?? 0,
                lines: renderer.info.render.lines
            };
        }
    };
    window.addEventListener('resize', drawFrame);
    window.plateStatus = { phase: 'initialized', revision: 0 };
}

function createAreaOverlay(canvas) {
    const context = canvas.getContext('2d');
    let preview = null;

    function drawLabel(text, anchorX, anchorY, above, width, height) {
        context.font = '12px "Segoe UI", sans-serif';
        const labelWidth = Math.ceil(context.measureText(text).width) + 12;
        const labelHeight = 22;
        const x = Math.max(2, Math.min(anchorX - (above ? labelWidth / 2 : 0), width - labelWidth - 2));
        const y = Math.max(2, Math.min(anchorY - (above ? labelHeight + 3 : 0), height - labelHeight - 2));
        context.lineWidth = 1;
        context.strokeStyle = preview.border;
        context.fillStyle = preview.background;
        context.beginPath();
        context.roundRect(x, y, labelWidth, labelHeight, 3);
        context.fill();
        context.stroke();
        context.fillStyle = preview.textColor;
        context.textBaseline = 'middle';
        context.fillText(text, x + 6, y + labelHeight / 2);
    }

    function drawGroupLabels(width, height) {
        context.fillStyle = preview.numberColor;
        for (const contours of preview.frameNumbers ?? []) {
            context.beginPath();
            for (const [first, ...points] of contours) {
                context.moveTo(...first);
                for (const point of points) context.lineTo(...point);
                context.closePath();
            }
            context.fill('evenodd');
        }
        for (const [text, x, y] of preview.groupLabels ?? []) {
            drawLabel(text, x, y, true, width, height);
        }
    }

    function draw() {
        const ratio = window.devicePixelRatio;
        const width = window.innerWidth;
        const height = window.innerHeight;
        const pixelWidth = Math.round(width * ratio);
        const pixelHeight = Math.round(height * ratio);
        if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
            canvas.width = pixelWidth;
            canvas.height = pixelHeight;
        }
        context.setTransform(ratio, 0, 0, ratio, 0, 0);
        context.clearRect(0, 0, width, height);
        if (!preview) return;

        if (preview.guides?.length) {
            context.lineWidth = 1;
            context.strokeStyle = preview.guideColor;
            context.setLineDash([4, 3]);
            context.beginPath();
            for (const [start, end] of preview.guides) {
                context.moveTo(...start);
                context.lineTo(...end);
            }
            context.stroke();
            context.setLineDash([]);
        }
        if (!preview.points?.length) {
            drawGroupLabels(width, height);
            return;
        }

        const { points, closed, closing, markers, handles, measurements, color, alpha, background } = preview;
        context.lineWidth = 2;
        context.strokeStyle = color;
        context.fillStyle = color;
        context.beginPath();
        context.moveTo(...points[0]);
        for (const point of points.slice(1)) context.lineTo(...point);
        if (closed) context.closePath();
        if (points.length >= 3) {
            context.globalAlpha = alpha / 255;
            context.fill();
            context.globalAlpha = 1;
        }
        context.stroke();

        if (closing) {
            context.setLineDash([5, 3]);
            context.beginPath();
            context.moveTo(...points.at(-1));
            context.lineTo(...points[0]);
            context.stroke();
            context.setLineDash([]);
        }
        if (markers) {
            points.forEach(([x, y], index) => {
                context.beginPath();
                context.arc(x, y, index === 0 ? 4 : 3, 0, Math.PI * 2);
                context.fill();
            });
        }
        context.fillStyle = background;
        for (const [x, y] of handles) {
            context.fillRect(x - 5, y - 5, 10, 10);
            context.strokeRect(x - 5, y - 5, 10, 10);
        }
        if (measurements) {
            const [text, anchorX, anchorY] = measurements;
            drawLabel(text, anchorX + 12, anchorY + 12, false, width, height);
        }
        drawGroupLabels(width, height);
    }

    window.addEventListener('resize', draw);
    return nextPreview => {
        preview = nextPreview;
        draw();
    };
}
