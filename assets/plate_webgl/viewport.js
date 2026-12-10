const bridge = window.viewport = { status: 'loading' };
let THREE;
let linearColors;
try {
    THREE = await import('./three.module.min.js');
    linearColors = Float32Array.from({ length: 256 }, (_, value) => new THREE.Color()
        .setRGB(value / 255, 0, 0, THREE.SRGBColorSpace).r);
    createViewport();
    bridge.status = 'initialized';
} catch (error) {
    bridge.status = String(error);
}

function matrix(elements) {
    return new THREE.Matrix4().set(...elements);
}

async function loadGeometry(token) {
    const response = await fetch(`mesh/${token}`);
    if (!response.ok) throw new Error('Could not read viewport geometry.');
    const data = await response.arrayBuffer();
    const [vertexCount, faceCount, lineCount, pointCount, colorCount, instanceCount, width, height] =
        new Uint32Array(data, 0, 8);
    const positions = new THREE.BufferAttribute(new Float32Array(data, 32, vertexCount * 3), 3);
    let offset = 32 + vertexCount * 12;
    const indices = [faceCount, lineCount, pointCount].map(count => {
        const index = new THREE.BufferAttribute(new Uint32Array(data, offset, count), 1);
        offset += count * 4;
        return index;
    });
    const colors = colorCount ? new Uint8Array(data, offset, colorCount) : null;
    offset += colorCount;
    const vertexColors = colors && new THREE.BufferAttribute(Float32Array.from(colors, (value, index) =>
        index % 4 === 3 ? value / 255 : linearColors[value]), 4);
    const instances = instanceCount ? new Float32Array(data, offset, 9 * instanceCount) : null;
    offset += 36 * instanceCount;
    let texture = null;
    let uv = null;
    if (width && height) {
        uv = new THREE.BufferAttribute(new Float32Array(data, offset, vertexCount * 2), 2);
        offset += vertexCount * 8;
        texture = new THREE.DataTexture(new Uint8Array(data, offset, 4 * width * height), width, height);
        texture.colorSpace = THREE.SRGBColorSpace;
        texture.minFilter = texture.magFilter = THREE.LinearFilter;
        texture.needsUpdate = true;
    }
    const makeGeometry = index => {
        const geometry = new THREE.BufferGeometry().setAttribute('position', positions).setIndex(index);
        if (vertexColors) geometry.setAttribute('color', vertexColors);
        if (uv) geometry.setAttribute('uv', uv);
        return geometry;
    };
    const [surface, lines, points] = indices.map(index => index.count ? makeGeometry(index) : null);
    if (surface) surface.computeVertexNormals();
    let edges;
    return {
        surface, lines, points, allPoints: makeGeometry(null), vertexColors: Boolean(vertexColors),
        instances, texture,
        getEdges: () => edges ??= surface && new THREE.WireframeGeometry(surface),
        dispose() {
            surface?.dispose();
            lines?.dispose();
            points?.dispose();
            this.allPoints.dispose();
            edges?.dispose();
            texture?.dispose();
        }
    };
}

function actorObject(style, geometry) {
    const group = new THREE.Group();
    group.matrix.copy(matrix(style.matrix));
    group.matrixAutoUpdate = false;
    const clippingPlanes = style.planes.map(([x, y, z, distance]) => new THREE.Plane(
        new THREE.Vector3(x, y, z), distance));
    const common = {
        color: geometry.vertexColors ? '#ffffff' : style.color, vertexColors: geometry.vertexColors,
        opacity: style.opacity, transparent: style.opacity < 1 || geometry.vertexColors || Boolean(geometry.texture),
        clippingPlanes, side: THREE.DoubleSide
    };
    const SurfaceMaterial = style.lighting ? THREE.MeshLambertMaterial : THREE.MeshBasicMaterial;
    if (geometry.texture) {
        const wrap = style.repeat ? THREE.RepeatWrapping : THREE.ClampToEdgeWrapping;
        if (geometry.texture.wrapS !== wrap) {
            geometry.texture.wrapS = geometry.texture.wrapT = wrap;
            geometry.texture.needsUpdate = true;
        }
    }
    if (geometry.instances && geometry.surface) {
        const material = new SurfaceMaterial({ ...common, wireframe: style.wire, map: geometry.texture });
        if (style.lighting) material.flatShading = style.flat;
        const instances = new THREE.InstancedMesh(geometry.surface, material, geometry.instances.length / 9);
        const transform = new THREE.Matrix4();
        const position = new THREE.Vector3();
        const direction = new THREE.Vector3();
        const axis = new THREE.Vector3(1, 0, 0);
        const scale = new THREE.Vector3();
        const rotation = new THREE.Quaternion();
        for (let index = 0; index < instances.count; index++) {
            const offset = index * 9;
            rotation.setFromUnitVectors(axis, direction.fromArray(geometry.instances, offset + 3).normalize());
            transform.compose(position.fromArray(geometry.instances, offset), rotation,
                scale.fromArray(geometry.instances, offset + 6));
            instances.setMatrixAt(index, transform);
        }
        instances.instanceMatrix.needsUpdate = true;
        group.add(instances);
        return group;
    }
    if (style.points || geometry.points) {
        group.add(new THREE.Points(style.points ? geometry.allPoints : geometry.points,
            new THREE.PointsMaterial({ ...common, size: style.pointSize, sizeAttenuation: false })));
    }
    if (!style.points && !style.wire && geometry.surface) {
        const material = new SurfaceMaterial({
            ...common, map: geometry.texture,
            polygonOffset: style.edges || Boolean(geometry.texture),
            polygonOffsetFactor: geometry.texture ? -1 : 1, polygonOffsetUnits: geometry.texture ? -1 : 1
        });
        if (style.lighting) material.flatShading = style.flat;
        group.add(new THREE.Mesh(geometry.surface, material));
    }
    if (!style.points && geometry.lines) {
        group.add(new THREE.LineSegments(geometry.lines, new THREE.LineBasicMaterial(common)));
    }
    if (!style.points && (style.wire || style.edges) && geometry.surface) {
        group.add(new THREE.LineSegments(geometry.getEdges(), new THREE.LineBasicMaterial({
            ...common, color: style.wire ? style.color : style.edgeColor, vertexColors: false
        })));
    }
    return group;
}

function drawAnnotations(element, entries, viewport, camera, width, height, pixelRatio) {
    const [left, bottom, right, top] = viewport;
    for (const annotation of entries) {
        const label = document.createElement('div');
        if (annotation.legend) {
            const [x, y] = annotation.position;
            label.style.left = `${100 * x}%`;
            label.style.bottom = `${100 * y}%`;
            const title = document.createElement('div');
            title.textContent = annotation.title;
            const colors = document.createElement('div');
            colors.className = annotation.vertical ? 'legend-vertical' : 'legend-colors';
            colors.style.background = `linear-gradient(to ${annotation.vertical ? 'top' : 'right'}, ${annotation.legend.join(',')})`;
            const labels = document.createElement('div');
            labels.className = 'legend-labels';
            for (const value of annotation.range) {
                const tick = document.createElement('span');
                tick.textContent = Number(value.toPrecision(4));
                labels.append(tick);
            }
            label.append(title, colors, labels);
        } else {
            let [x, y] = annotation.pixels ?? [0, 0];
            if (annotation.world) {
                const point = new THREE.Vector3(...annotation.world).project(camera);
                if (Math.max(Math.abs(point.x), Math.abs(point.y), Math.abs(point.z)) > 1) continue;
                x = width * (left + (right - left) * (1 + point.x) / 2);
                y = height * (bottom + (top - bottom) * (1 + point.y) / 2);
            } else {
                x /= pixelRatio;
                y /= pixelRatio;
            }
            label.style.left = `${x}px`;
            label.style.bottom = `${y}px`;
            label.style.color = annotation.color;
            label.style.fontSize = `${annotation.size}px`;
            label.textContent = annotation.text;
        }
        element.append(label);
    }
}

function createViewport() {
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.autoClear = false;
    renderer.localClippingEnabled = true;
    renderer.domElement.addEventListener('webglcontextlost', event => {
        event.preventDefault();
        bridge.status = 'The WebGL context was lost.';
    });
    renderer.domElement.style.width = renderer.domElement.style.height = '100%';
    document.body.prepend(renderer.domElement);
    const annotations = document.getElementById('annotations');
    const geometryCache = new Map();
    let objects = new Map();
    let frame = [];
    let views = [];
    let revision = 0;
    let committedRevision = 0;
    let canvasWidth = 0;
    let canvasHeight = 0;
    let readyMeshes = [];
    bridge.result = () => ({ status: bridge.status, meshes: readyMeshes });

    function draw() {
        const width = window.innerWidth;
        const height = window.innerHeight;
        if (!width || !height || committedRevision !== revision) return;
        const pixelRatio = window.devicePixelRatio;
        if (canvasWidth !== width || canvasHeight !== height || renderer.getPixelRatio() !== pixelRatio) {
            renderer.setDrawingBufferSize(width, height, pixelRatio);
            canvasWidth = width;
            canvasHeight = height;
        }
        renderer.setScissorTest(false);
        renderer.setClearColor(frame[0]?.background ?? 'white');
        renderer.clear();
        annotations.replaceChildren();
        frame.forEach(({ viewport, scene, camera, headlight, lights }, index) => {
            const { view, projection, annotations: entries, lights: lightStates, scale } = views[index];
            const [left, bottom, right, top] = viewport;
            renderer.setViewport(width * left, height * bottom, width * (right - left), height * (top - bottom));
            renderer.setScissor(width * left, height * bottom, width * (right - left), height * (top - bottom));
            renderer.setScissorTest(true);
            renderer.clearDepth();
            camera.matrix.set(...view).invert();
            camera.updateMatrixWorld(true);
            camera.projectionMatrix.set(...projection);
            camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert();
            headlight?.position.set(0.3, 0.8, 1).transformDirection(camera.matrix);
            lights.forEach((light, lightIndex) => {
                const info = lightStates[lightIndex];
                light.color.set(info.color);
                light.intensity = Math.max(0, 2 * info.intensity);
                light.position.fromArray(info.position);
                light.target.position.fromArray(info.target);
            });
            renderer.render(scene, camera);
            drawAnnotations(annotations, entries, viewport, camera, width, height, pixelRatio);
            if (scale) {
                const label = document.createElement('div');
                const unitsPerPixel = 2 * scale.depth / (width * Math.abs(projection[0]));
                const target = unitsPerPixel * 100;
                const base = 10 ** Math.floor(Math.log10(target));
                const units = [5, 2, 1].map(value => value * base).find(value => value <= target);
                if (Number.isFinite(units) && units > 0) {
                    label.className = 'scale';
                    label.textContent = `${Number(units.toPrecision(4))} mm`;
                    label.style.cssText = `left:50%;bottom:6px;transform:translateX(-50%);width:${units / unitsPerPixel}px`;
                    annotations.append(label);
                }
            }
        });
    }

    bridge.setView = nextViews => {
        views = nextViews;
        draw();
    };

    bridge.setFrame = async (layers, nextViews) => {
        const id = ++revision;
        views = nextViews;
        const meshes = new Set(layers.flatMap(layer => layer.actors.map(actor => actor.mesh)));
        bridge.status = 'loading';
        try {
            for (const mesh of meshes) {
                if (!geometryCache.has(mesh)) geometryCache.set(mesh, loadGeometry(mesh));
            }
            const geometries = new Map(await Promise.all([...meshes].map(async mesh =>
                [mesh, await geometryCache.get(mesh)])));
            if (id !== revision) return;
            const nextObjects = new Map();
            frame = layers.map(layer => {
                const scene = new THREE.Scene();
                scene.add(new THREE.AmbientLight(0xffffff, 1.5));
                const headlight = layer.lightCount ? null : new THREE.DirectionalLight(0xffffff, 2.2);
                if (headlight) scene.add(headlight);
                const lights = Array.from({ length: layer.lightCount }, () => {
                    const light = new THREE.DirectionalLight();
                    scene.add(light, light.target);
                    return light;
                });
                const camera = new THREE.Camera();
                camera.matrixAutoUpdate = false;
                layer.actors.forEach((actor, index) => {
                    const key = JSON.stringify([layer.layer, index, actor]);
                    const object = objects.get(key) ?? actorObject(actor, geometries.get(actor.mesh));
                    nextObjects.set(key, object);
                    scene.add(object);
                });
                return { viewport: layer.viewport, background: layer.background, scene, camera, headlight, lights };
            });
            for (const [key, object] of objects) {
                if (!nextObjects.has(key)) object.children.forEach(child => {
                    child.material.dispose();
                    if (child.isInstancedMesh) child.dispose();
                });
            }
            objects = nextObjects;
            for (const [key, geometry] of geometryCache) {
                if (!meshes.has(key)) {
                    geometry.then(value => value.dispose(), () => {});
                    geometryCache.delete(key);
                }
            }
            committedRevision = id;
            draw();
            readyMeshes = [...meshes];
            bridge.status = 'ready';
        } catch (error) {
            if (id === revision) bridge.status = String(error);
        }
    };
    window.addEventListener('resize', draw);
    let pixelRatioQuery;
    function watchPixelRatio() {
        pixelRatioQuery = window.matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
        pixelRatioQuery.addEventListener('change', () => {
            watchPixelRatio();
            draw();
        }, { once: true });
    }
    watchPixelRatio();
}
