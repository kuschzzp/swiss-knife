/** 程序化人体骨骼与网格：固定骨长的父子关节链，避免拖动时四肢脱节。 */
import * as THREE from 'three'
import { jointNames } from './types.ts'
import type { JointName, PoseState } from './types.ts'

export const jointLayout: Record<
  JointName,
  { parent: JointName | null; offset: [number, number, number] }
> = {
  pelvis: { parent: null, offset: [0, 0, 0] },
  spine: { parent: 'pelvis', offset: [0, 0.13, 0] },
  chest: { parent: 'spine', offset: [0, 0.18, 0] },
  neck: { parent: 'chest', offset: [0, 0.25, 0] },
  head: { parent: 'neck', offset: [0, 0.11, 0] },
  leftShoulder: { parent: 'chest', offset: [0.23, 0.14, 0] },
  leftElbow: { parent: 'leftShoulder', offset: [0, -0.29, 0] },
  leftWrist: { parent: 'leftElbow', offset: [0, -0.26, 0] },
  rightShoulder: { parent: 'chest', offset: [-0.23, 0.14, 0] },
  rightElbow: { parent: 'rightShoulder', offset: [0, -0.29, 0] },
  rightWrist: { parent: 'rightElbow', offset: [0, -0.26, 0] },
  leftHip: { parent: 'pelvis', offset: [0.1, -0.035, 0] },
  leftKnee: { parent: 'leftHip', offset: [0, -0.44, 0] },
  leftAnkle: { parent: 'leftKnee', offset: [0, -0.42, 0] },
  rightHip: { parent: 'pelvis', offset: [-0.1, -0.035, 0] },
  rightKnee: { parent: 'rightHip', offset: [0, -0.44, 0] },
  rightAnkle: { parent: 'rightKnee', offset: [0, -0.42, 0] },
}

export function createMannequin() {
  const root = new THREE.Group(),
    skeleton = new THREE.Group()
  const groups = {} as Record<JointName, THREE.Group>
  const skin = new THREE.MeshStandardMaterial({ color: 0xc2bdaf, roughness: 0.6, metalness: 0.08 })
  const joints = new THREE.MeshStandardMaterial({
    color: 0x8f949b,
    roughness: 0.5,
    metalness: 0.15,
  })
  const bodyMeshes: THREE.Mesh[] = [],
    markers: THREE.Mesh[] = [],
    pickable: THREE.Object3D[] = []
  const skeletonMeshes: { mesh: THREE.Mesh; from: JointName; to: JointName }[] = []
  const skeletonNodes: { mesh: THREE.Mesh; joint: JointName }[] = []
  const selectedMaterial = new THREE.MeshBasicMaterial({ color: 0x096fdf, depthTest: false })
  const markerMaterial = new THREE.MeshBasicMaterial({
    color: 0x6a9ac6,
    transparent: true,
    opacity: 0.7,
    depthTest: false,
  })
  const sphere = new THREE.SphereGeometry(1, 24, 16)
  const markerGeometry = new THREE.SphereGeometry(0.025, 14, 10)
  const axis = new THREE.AxesHelper(0.22)
  axis.visible = false
  function shape(
    joint: JointName,
    geometry: THREE.BufferGeometry,
    scale: [number, number, number],
    position: [number, number, number],
    material: THREE.Material = skin,
  ) {
    const mesh = new THREE.Mesh(geometry, material)
    mesh.scale.set(...scale)
    mesh.position.set(...position)
    mesh.castShadow = true
    mesh.receiveShadow = true
    mesh.userData.joint = joint
    groups[joint].add(mesh)
    bodyMeshes.push(mesh)
    pickable.push(mesh)
    return mesh
  }
  function segment(joint: JointName, length: number, top: number, bottom: number) {
    shape(
      joint,
      new THREE.CylinderGeometry(top, bottom, length, 20),
      [1, 1, 1],
      [0, -length / 2, 0],
    )
    shape(joint, sphere, [top, top, top], [0, 0, 0], joints)
  }
  for (const joint of jointNames) {
    const group = new THREE.Group()
    group.position.set(...jointLayout[joint].offset)
    group.name = joint
    groups[joint] = group
    const parent = jointLayout[joint].parent
    ;(parent ? groups[parent] : root).add(group)
  }
  shape('pelvis', sphere, [0.17, 0.125, 0.12], [0, 0, 0])
  shape('spine', sphere, [0.145, 0.16, 0.105], [0, 0.045, 0])
  shape('chest', sphere, [0.225, 0.18, 0.125], [0, 0.075, 0])
  // 肩颈之间使用实际网格连接；头部和肢体随父关节一起运动。
  shape('neck', new THREE.CylinderGeometry(0.049, 0.06, 0.12, 20), [1, 1, 1], [0, 0.04, 0])
  shape('head', sphere, [0.095, 0.125, 0.095], [0, 0.08, 0])
  shape('head', sphere, [0.022, 0.026, 0.026], [0, 0.075, 0.091])
  shape('head', sphere, [0.018, 0.036, 0.018], [0.092, 0.075, 0])
  shape('head', sphere, [0.018, 0.036, 0.018], [-0.092, 0.075, 0])
  for (const side of ['left', 'right'] as const) {
    const shoulder = `${side}Shoulder` as JointName,
      elbow = `${side}Elbow` as JointName,
      wrist = `${side}Wrist` as JointName,
      hip = `${side}Hip` as JointName,
      knee = `${side}Knee` as JointName,
      ankle = `${side}Ankle` as JointName
    segment(shoulder, 0.29, 0.055, 0.042)
    segment(elbow, 0.26, 0.043, 0.03)
    segment(hip, 0.44, 0.08, 0.055)
    segment(knee, 0.42, 0.055, 0.035)
    shape(wrist, sphere, [0.035, 0.065, 0.023], [0, -0.05, 0])
    shape(ankle, sphere, [0.047, 0.035, 0.095], [0, -0.025, 0.052])
    // 手掌、拇指与四指只是姿态参考几何，不引入额外模型许可或网络请求。
    for (let i = 0; i < 4; i++) {
      const finger = shape(
        wrist,
        new THREE.CapsuleGeometry(0.007, 0.035, 4, 8),
        [1, 1, 1],
        [(i - 1.5) * 0.014, -0.112, 0],
      )
      finger.rotation.z = (i - 1.5) * -0.025
    }
    const thumb = shape(
      wrist,
      new THREE.CapsuleGeometry(0.009, 0.027, 4, 8),
      [1, 1, 1],
      [side === 'left' ? 0.038 : -0.038, -0.055, 0.005],
    )
    thumb.rotation.z = side === 'left' ? -0.55 : 0.55
  }
  for (const joint of jointNames) {
    const marker = new THREE.Mesh(markerGeometry, markerMaterial)
    marker.userData.joint = joint
    marker.renderOrder = 5
    groups[joint].add(marker)
    markers.push(marker)
    pickable.push(marker)
    const parent = jointLayout[joint].parent
    const color = joint.startsWith('left')
      ? 0x217dd7
      : joint.startsWith('right')
        ? 0xe88b56
        : 0x7b6dcc
    const node = new THREE.Mesh(
      new THREE.SphereGeometry(joint === 'head' ? 0.085 : 0.024, 16, 12),
      new THREE.MeshBasicMaterial({ color }),
    )
    if (joint === 'head') node.scale.set(1, 1.3, 0.9)
    skeleton.add(node)
    skeletonNodes.push({ mesh: node, joint })
    if (!parent) continue
    const mesh = new THREE.Mesh(
      new THREE.CylinderGeometry(0.012, 0.012, 1, 10),
      new THREE.MeshBasicMaterial({ color }),
    )
    skeleton.add(mesh)
    skeletonMeshes.push({ mesh, from: parent, to: joint })
  }
  let selected: JointName = 'leftShoulder',
    editing = true
  function update(state: PoseState) {
    root.position.y = state.height
    root.rotation.y = THREE.MathUtils.degToRad(state.yaw)
    root.scale.setScalar(state.bodyScale)
    for (const joint of jointNames) {
      const r = state.rotations[joint]
      groups[joint].rotation.set(
        THREE.MathUtils.degToRad(r.x),
        THREE.MathUtils.degToRad(r.y),
        THREE.MathUtils.degToRad(r.z),
        'XYZ',
      )
    }
    root.updateMatrixWorld(true)
    for (const { mesh, joint } of skeletonNodes) {
      mesh.position.copy(groups[joint].getWorldPosition(new THREE.Vector3()))
      mesh.scale.setScalar(state.bodyScale)
      if (joint === 'head') {
        mesh.scale.y *= 1.3
        mesh.scale.z *= 0.9
        mesh.position.add(
          new THREE.Vector3(0, 0.075 * state.bodyScale, 0).applyQuaternion(
            groups[joint].getWorldQuaternion(new THREE.Quaternion()),
          ),
        )
      }
    }
    for (const { mesh, from, to } of skeletonMeshes) {
      const a = groups[from].getWorldPosition(new THREE.Vector3()),
        b = groups[to].getWorldPosition(new THREE.Vector3()),
        delta = b.clone().sub(a)
      mesh.position.copy(a.add(b).multiplyScalar(0.5))
      mesh.scale.y = delta.length()
      mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), delta.normalize())
    }
    bodyMeshes.forEach((mesh) => (mesh.visible = !state.skeleton))
    skeleton.visible = state.skeleton
    select(selected, editing)
  }
  function select(joint: JointName, enabled: boolean) {
    selected = joint
    editing = enabled
    markers.forEach((marker) => {
      marker.visible = enabled
      marker.material = marker.userData.joint === joint ? selectedMaterial : markerMaterial
    })
    groups[joint].add(axis)
    axis.visible = enabled
  }
  function setHelpersVisible(visible: boolean) {
    markers.forEach((marker) => (marker.visible = visible && editing))
    axis.visible = visible && editing
  }
  return { root, skeleton, pickable, update, select, setHelpersVisible }
}
