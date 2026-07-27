import * as THREE from "three";

import type { SectionAxis, SectionSettings } from "../../domain/SectionSettings";
import type { PreviewMesh } from "../../domain/PreviewMesh";
import {
  MATERIAL_CUT_COLOR,
  SECTION_POSITION_MAX,
  SECTION_POSITION_MIN,
  TETRA_SECTION_LINE_COLOR,
  TETRA_SECTION_LINE_OPACITY,
} from "../constants/sectionSettingsOptions";
import { createTetrahedralSectionLines } from "./createTetrahedralSectionLines";

const CAP_COLOR = 0x6f854b;
const STENCIL_RENDER_ORDER = 1;
const CAP_RENDER_ORDER = 2;
const PLANE_NORMAL = new THREE.Vector3(0, 0, 1);

/** Own renderer clipping and the matching stencil-filled section cap. */
export class SectionCapController {
  private readonly plane = new THREE.Plane(new THREE.Vector3(0, 0, -1), 0);
  private readonly stencilGroup: THREE.Group;
  private readonly capMesh: THREE.Mesh;
  private readonly tetraLines: THREE.LineSegments;
  private readonly bounds: THREE.Box3;
  private readonly modelPosition: THREE.Vector3;

  public constructor(
    private readonly renderer: THREE.WebGLRenderer, scene: THREE.Scene,
    model: THREE.Mesh<THREE.BufferGeometry, THREE.MeshPhysicalMaterial>,
    radius: number, private readonly data: PreviewMesh,
  ) {
    this.stencilGroup = createStencilGroup(model.geometry, this.plane);
    this.stencilGroup.position.copy(model.position);
    this.capMesh = createCapMesh(radius);
    this.tetraLines = createTetraLines();
    this.bounds = modelBounds(model);
    this.modelPosition = model.position.clone();
    this.tetraLines.position.copy(model.position);
    scene.add(this.stencilGroup, this.capMesh, this.tetraLines);
    this.setVisible(false, false);
  }

  /** Move and style the shared section plane without rebuilding geometry. */
  public configure(settings: SectionSettings, materialColor: THREE.ColorRepresentation): void {
    const normal = axisNormal(settings.axis);
    const point = sectionPoint(this.bounds, settings.axis, settings.position);
    this.plane.setFromNormalAndCoplanarPoint(normal, point);
    this.capMesh.position.copy(point);
    this.capMesh.quaternion.setFromUnitVectors(PLANE_NORMAL, normal);
    if (settings.enabled && !settings.cap) {
      this.updateTetraLines(settings.axis, localCoordinate(point, this.modelPosition, settings.axis));
    }
    this.setColor(settings.cutColor === MATERIAL_CUT_COLOR ? materialColor : settings.cutColor);
  }

  /** Enable the section plane and optional solid cap. */
  public setVisible(sectionVisible: boolean, capVisible: boolean): void {
    this.renderer.localClippingEnabled = sectionVisible;
    this.stencilGroup.visible = sectionVisible && capVisible;
    this.capMesh.visible = sectionVisible && capVisible;
    this.tetraLines.visible = sectionVisible && !capVisible && this.data.tetrahedra.length > 0;
  }

  /** Return the clipping plane shared by the primary model material. */
  public clippingPlanes(sectionVisible: boolean): THREE.Plane[] {
    return sectionVisible ? [this.plane] : [];
  }

  /** Keep the section cap synchronized with the selected material color. */
  public setColor(color: THREE.ColorRepresentation): void {
    (this.capMesh.material as THREE.MeshStandardMaterial).color.set(color);
  }

  /** Use the active display geometry for stencil-based cut-face filling. */
  public setGeometry(geometry: THREE.BufferGeometry): void {
    this.stencilGroup.children.forEach(child => {
      (child as THREE.Mesh).geometry = geometry;
    });
  }

  /** Dispose section-only GPU resources. */
  public dispose(): void {
    this.stencilGroup.children.forEach(child => disposeMesh(child));
    this.capMesh.geometry.dispose();
    (this.capMesh.material as THREE.Material).dispose();
    this.tetraLines.geometry.dispose();
    (this.tetraLines.material as THREE.Material).dispose();
  }

  private updateTetraLines(axis: SectionAxis, coordinate: number): void {
    const geometry = createTetrahedralSectionLines(this.data, axis, coordinate);
    this.tetraLines.geometry.dispose();
    this.tetraLines.geometry = geometry;
  }
}

function createStencilGroup(geometry: THREE.BufferGeometry, plane: THREE.Plane): THREE.Group {
  const group = new THREE.Group();
  group.add(stencilMesh(geometry, plane, THREE.BackSide, THREE.IncrementWrapStencilOp));
  group.add(stencilMesh(geometry, plane, THREE.FrontSide, THREE.DecrementWrapStencilOp));
  return group;
}

function stencilMesh(
  geometry: THREE.BufferGeometry,
  plane: THREE.Plane,
  side: THREE.Side,
  operation: THREE.StencilOp,
): THREE.Mesh {
  const material = stencilMaterial(plane, side, operation);
  const mesh = new THREE.Mesh(geometry, material);
  mesh.renderOrder = STENCIL_RENDER_ORDER;
  return mesh;
}

function stencilMaterial(plane: THREE.Plane, side: THREE.Side, operation: THREE.StencilOp) {
  return new THREE.MeshBasicMaterial({
    colorWrite: false, depthWrite: false, depthTest: false, side,
    clippingPlanes: [plane], stencilWrite: true,
    stencilFunc: THREE.AlwaysStencilFunc, stencilFail: operation,
    stencilZFail: operation, stencilZPass: operation,
  });
}

function createCapMesh(radius: number): THREE.Mesh {
  const material = capMaterial();
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(radius * 4, radius * 4), material);
  mesh.renderOrder = CAP_RENDER_ORDER;
  mesh.onAfterRender = renderer => renderer.clearStencil();
  return mesh;
}

function createTetraLines(): THREE.LineSegments {
  const material = new THREE.LineBasicMaterial({
    color: TETRA_SECTION_LINE_COLOR,
    opacity: TETRA_SECTION_LINE_OPACITY,
    transparent: true,
    depthTest: false,
  });
  const lines = new THREE.LineSegments(new THREE.BufferGeometry(), material);
  lines.renderOrder = CAP_RENDER_ORDER + 1;
  return lines;
}

function capMaterial(): THREE.MeshStandardMaterial {
  return new THREE.MeshStandardMaterial({
    color: CAP_COLOR, metalness: 0.05, roughness: 0.72,
    side: THREE.DoubleSide,
    stencilWrite: true, stencilRef: 0, stencilFunc: THREE.NotEqualStencilFunc,
    stencilFail: THREE.ReplaceStencilOp, stencilZFail: THREE.ReplaceStencilOp,
    stencilZPass: THREE.ReplaceStencilOp,
  });
}

function modelBounds(model: THREE.Mesh<THREE.BufferGeometry, THREE.Material>): THREE.Box3 {
  model.geometry.computeBoundingBox();
  return (model.geometry.boundingBox?.clone() ?? new THREE.Box3()).translate(model.position);
}

function axisNormal(axis: SectionAxis): THREE.Vector3 {
  if (axis === "X") return new THREE.Vector3(-1, 0, 0);
  if (axis === "Y") return new THREE.Vector3(0, -1, 0);
  return new THREE.Vector3(0, 0, -1);
}

function sectionPoint(bounds: THREE.Box3, axis: SectionAxis, position: number): THREE.Vector3 {
  const ratio = sectionRatio(position);
  const point = bounds.getCenter(new THREE.Vector3());
  point[axis.toLowerCase() as "x" | "y" | "z"] = THREE.MathUtils.lerp(axisMinimum(bounds, axis), axisMaximum(bounds, axis), ratio);
  return point;
}

function sectionRatio(position: number): number {
  const bounded = THREE.MathUtils.clamp(position, SECTION_POSITION_MIN, SECTION_POSITION_MAX);
  return (bounded - SECTION_POSITION_MIN) / (SECTION_POSITION_MAX - SECTION_POSITION_MIN);
}

function localCoordinate(point: THREE.Vector3, position: THREE.Vector3, axis: SectionAxis): number {
  const key = axis.toLowerCase() as "x" | "y" | "z";
  return point[key] - position[key];
}

function axisMinimum(bounds: THREE.Box3, axis: SectionAxis): number {
  return bounds.min[axis.toLowerCase() as "x" | "y" | "z"];
}

function axisMaximum(bounds: THREE.Box3, axis: SectionAxis): number {
  return bounds.max[axis.toLowerCase() as "x" | "y" | "z"];
}

function disposeMesh(object: THREE.Object3D): void {
  if (!(object instanceof THREE.Mesh)) return;
  (object.material as THREE.Material).dispose();
}
