/** 三维姿势的可序列化领域契约。所有旋转均为角度制，长度单位为米。 */
export const jointNames = [
  'pelvis',
  'spine',
  'chest',
  'neck',
  'head',
  'leftShoulder',
  'leftElbow',
  'leftWrist',
  'rightShoulder',
  'rightElbow',
  'rightWrist',
  'leftHip',
  'leftKnee',
  'leftAnkle',
  'rightHip',
  'rightKnee',
  'rightAnkle',
] as const
export type JointName = (typeof jointNames)[number]
export type Axis = 'x' | 'y' | 'z'
export type Rotation = Record<Axis, number>
export type CameraView = 'front' | 'back' | 'left' | 'right' | 'three-quarter' | 'top'
export type PoseBackground = 'paper' | 'white' | 'dark'
export type ExportRatio = 'portrait' | 'square' | 'landscape'
export interface PoseState {
  version: 1
  presetId: string
  name: string
  rotations: Record<JointName, Rotation>
  height: number
  yaw: number
  bodyScale: number
  background: PoseBackground
  skeleton: boolean
  grid: boolean
  prop: 'none' | 'chair'
  ratio: ExportRatio
  camera: { position: [number, number, number]; target: [number, number, number]; zoom: number }
}
export interface PosePreset {
  id: string
  name: string
  category: string
  description: string
  rotations?: Partial<Record<JointName, Partial<Rotation>>>
  height?: number
  yaw?: number
  prop?: 'none' | 'chair'
}
export interface PoseExport {
  file: File
  name: string
  description: string
}
export const jointLabels: Record<JointName, string> = {
  pelvis: '骨盆',
  spine: '腰部',
  chest: '胸部',
  neck: '颈部',
  head: '头部',
  leftShoulder: '左肩',
  leftElbow: '左肘',
  leftWrist: '左手腕',
  rightShoulder: '右肩',
  rightElbow: '右肘',
  rightWrist: '右手腕',
  leftHip: '左髋',
  leftKnee: '左膝',
  leftAnkle: '左脚踝',
  rightHip: '右髋',
  rightKnee: '右膝',
  rightAnkle: '右脚踝',
}
export const viewLabels: Record<CameraView, string> = {
  front: '正面',
  back: '背面',
  left: '左侧',
  right: '右侧',
  'three-quarter': '四分之三',
  top: '俯视',
}
export const exportSizes: Record<ExportRatio, [number, number]> = {
  portrait: [768, 1024],
  square: [1024, 1024],
  landscape: [1024, 768],
}
