import type { ExportRatio, JointName, PoseBackground, PoseState, Rotation } from './types.ts'

export type Vec3 = [number, number, number]
export type Side = 'left' | 'right'
export const fingerNames = ['thumb', 'index', 'middle', 'ring', 'pinky'] as const
export type FingerName = (typeof fingerNames)[number]

/** Three local rotations per finger, from the base to the tip. Angles are in degrees. */
export type HandPose = Record<FingerName, [Rotation, Rotation, Rotation]>
export type SceneJoint = JointName | 'leftToe' | 'rightToe' | 'leftClavicle' | 'rightClavicle'
export type SceneRenderMode = 'mannequin' | 'skeleton' | 'depth'
export type ScenePropKind =
  | 'chair'
  | 'table'
  | 'step'
  | 'bench'
  | 'stool'
  | 'eyes'
  | 'glasses'
  | 'sunglasses'
  | 'umbrella'
  | 'fan'
  | 'book'
  | 'phone'
  | 'camera'
  | 'flower'
  | 'bag'
export type ScenePoint =
  'leftPalm' | 'rightPalm' | 'leftFoot' | 'rightFoot' | 'leftForefoot' | 'rightForefoot' | 'seat'

export interface SceneFigure {
  id: string
  name: string
  position: Vec3
  rotation: Rotation
  scale: number
  proportions: { torso: number; arms: number; legs: number }
  rotations: Record<SceneJoint, Rotation>
  hands: Record<Side, HandPose>
  visible: boolean
  locked: boolean
}

export interface SceneProp {
  id: string
  kind: ScenePropKind
  position: Vec3
  rotation: Rotation
  scale: Vec3
}

export interface SceneEndpoint {
  figureId: string
  point: ScenePoint
}

export type SceneContactTarget =
  | (SceneEndpoint & { kind: 'figure' })
  | { kind: 'world'; position: Vec3; rotation: Rotation }
  | { kind: 'prop'; propId: string; offset: Vec3; rotation: Rotation }

export interface SceneContact {
  id: string
  source: SceneEndpoint
  target: SceneContactTarget
}

export type SceneCamera = PoseState['camera']

export interface SavedSceneView {
  id: string
  name: string
  camera: SceneCamera
  ratio: ExportRatio
}

export interface ScenePoseDocument {
  version: 2
  name: string
  figures: SceneFigure[]
  props: SceneProp[]
  contacts: SceneContact[]
  views: SavedSceneView[]
  camera: SceneCamera
  ratio: ExportRatio
  background: PoseBackground
  grid: boolean
  renderMode: SceneRenderMode
  asset?: { kind: 'hand'; side: Side } | { kind: 'figure' }
}
