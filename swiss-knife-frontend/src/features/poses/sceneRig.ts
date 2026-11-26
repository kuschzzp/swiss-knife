import * as THREE from 'three'
import { sceneJointNames } from './sceneDocument.ts'
import { createFigureGeometry } from './sceneFigureGeometry.ts'
import {
  applyScenePropTransform,
  createKinematicFigure,
  getFingerLayout,
  getSceneJointLayout,
  getScenePropSurface,
  setSceneRotation,
} from './sceneKinematics.ts'
import { createPropMeshes } from './scenePropMeshes.ts'
import { fingerNames } from './sceneTypes.ts'
import type {
  FingerName,
  SceneFigure,
  SceneJoint,
  SceneProp,
  SceneRenderMode,
  Side,
  Vec3,
} from './sceneTypes.ts'

export type SceneSelection =
  | { kind: 'figure'; figureId: string; joint?: SceneJoint }
  | { kind: 'finger'; figureId: string; side: Side; finger: FingerName; segment: 0 | 1 | 2 }
  | { kind: 'prop'; propId: string }

const sides = ['left', 'right'] as const
const phalanges = [0, 1, 2] as const
const up = new THREE.Vector3(0, 1, 0)
const torsoJoints = ['pelvis', 'spine', 'chest', 'neck'] as const

export function createRigResources() {
  const sphere = new THREE.SphereGeometry(1, 24, 16)
  const cylinder = new THREE.CylinderGeometry(1, 0.72, 1, 20)
  const geometry = createFigureGeometry()
  const props = createPropMeshes()
  const skin = new THREE.MeshStandardMaterial({ color: 0xbbb7ac, roughness: 0.83 })
  const marker = new THREE.MeshBasicMaterial({
    color: 0x286eaa,
    depthTest: false,
    depthWrite: false,
    transparent: true,
    opacity: 0.78,
  })
  const highlight = new THREE.MeshBasicMaterial({
    color: 0xffae5e,
    depthTest: false,
    depthWrite: false,
  })
  const colors = {
    left: new THREE.MeshBasicMaterial({ color: 0x227fca }),
    right: new THREE.MeshBasicMaterial({ color: 0xd46b45 }),
    center: new THREE.MeshBasicMaterial({ color: 0x745cba }),
  }
  const depth = new THREE.ShaderMaterial({
    toneMapped: false,
    side: THREE.DoubleSide,
    uniforms: { nearDepth: { value: 1 }, farDepth: { value: 5 } },
    vertexShader: `
      #include <skinning_pars_vertex>
      varying float viewDepth;
      void main() {
        vec3 transformed = position;
        #include <skinbase_vertex>
        #include <skinning_vertex>
        vec4 positionInView = modelViewMatrix * vec4(transformed, 1.0);
        viewDepth = -positionInView.z;
        gl_Position = projectionMatrix * positionInView;
      }
    `,
    fragmentShader: `
      varying float viewDepth;
      uniform float nearDepth;
      uniform float farDepth;
      void main() {
        float lightness = 1.0 - clamp((viewDepth - nearDepth) / (farDepth - nearDepth), 0.0, 1.0);
        gl_FragColor = vec4(vec3(0.12 + 0.88 * lightness), 1.0);
      }
    `,
  })
  function dispose() {
    sphere.dispose()
    cylinder.dispose()
    for (const part of Object.values(geometry)) part.dispose()
    props.dispose()
    for (const material of [skin, marker, highlight, depth, ...Object.values(colors)])
      material.dispose()
  }
  return { sphere, cylinder, geometry, props, skin, marker, highlight, colors, depth, dispose }
}

type Resources = ReturnType<typeof createRigResources>

export function createSceneRig(initial: SceneFigure, resources: Resources) {
  const rig = createKinematicFigure()
  const { root, groups } = rig
  const skeleton = new THREE.Group()
  const assembly = new THREE.Group()
  assembly.add(root, skeleton)
  const body: { mesh: THREE.Mesh; material: THREE.Material }[] = []
  const selectionMarkers: THREE.Mesh[] = []
  const skeletonMeshes: THREE.Mesh[] = []
  const links: { mesh: THREE.Mesh; from: THREE.Object3D; to: THREE.Object3D; radius: number }[] = []
  const nodes: { mesh: THREE.Mesh; source: THREE.Object3D; radius: number }[] = []
  const segmentMeshes: { mesh: THREE.Mesh; to: SceneJoint; radius: number }[] = []
  const fingerGroups = {} as Record<Side, Record<FingerName, THREE.Group[]>>
  const { sphere, cylinder, geometry, skin, marker, highlight, colors } = resources

  function shape(
    parent: THREE.Object3D,
    selection: SceneSelection,
    geometry: THREE.BufferGeometry,
    scale: Vec3,
    position: Vec3,
    material: THREE.Material = skin,
  ) {
    const mesh = new THREE.Mesh(geometry, material)
    mesh.scale.set(...scale)
    mesh.position.set(...position)
    mesh.userData.selection = selection
    mesh.castShadow = true
    mesh.receiveShadow = true
    parent.add(mesh)
    body.push({ mesh, material })
    return mesh
  }

  function jointSelection(joint: SceneJoint): SceneSelection {
    return { kind: 'figure', figureId: initial.id, joint }
  }

  function colorFor(joint: SceneJoint) {
    return joint.startsWith('left')
      ? colors.left
      : joint.startsWith('right')
        ? colors.right
        : colors.center
  }

  function selectionMark(parent: THREE.Object3D, selection: SceneSelection, radius: number) {
    const mesh = new THREE.Mesh(sphere, marker)
    mesh.scale.setScalar(radius)
    mesh.userData.selection = selection
    mesh.renderOrder = 5
    selectionMarkers.push(mesh)
    parent.add(mesh)
  }

  function skeletonNode(
    source: THREE.Object3D,
    selection: SceneSelection,
    color: THREE.Material,
    radius: number,
  ) {
    const mesh = new THREE.Mesh(sphere, color)
    mesh.userData.selection = selection
    nodes.push({ mesh, source, radius })
    skeleton.add(mesh)
    skeletonMeshes.push(mesh)
  }

  function skeletonLink(
    from: THREE.Object3D,
    to: THREE.Object3D,
    selection: SceneSelection,
    color: THREE.Material,
    radius: number,
  ) {
    const mesh = new THREE.Mesh(cylinder, color)
    mesh.userData.selection = selection
    links.push({ mesh, from, to, radius })
    skeleton.add(mesh)
    skeletonMeshes.push(mesh)
  }

  function jointShape(joint: SceneJoint, scale: Vec3, position: Vec3, material = skin) {
    return shape(groups[joint], jointSelection(joint), sphere, scale, position, material)
  }

  const rest = getSceneJointLayout({ proportions: { torso: 1, arms: 1, legs: 1 } })
  let height = 0
  const torsoBones = torsoJoints.map((name) => {
    const bone = new THREE.Bone()
    height += rest[name].offset[1]
    bone.position.y = height
    root.add(bone)
    return bone
  })
  const torso = new THREE.SkinnedMesh(geometry.torso, skin)
  torso.userData.selection = jointSelection('chest')
  torso.castShadow = true
  torso.receiveShadow = true
  torso.boundingSphere = new THREE.Sphere(new THREE.Vector3(0, 0.22, 0), 1.24)
  root.add(torso)
  root.updateWorldMatrix(true, true)
  torso.bind(new THREE.Skeleton(torsoBones))
  body.push({ mesh: torso, material: skin })

  function segment(
    joint: SceneJoint,
    to: SceneJoint,
    radius: number,
    profile: THREE.BufferGeometry,
  ) {
    const mesh = shape(groups[joint], jointSelection(joint), profile, [1, 1, 1], [0, 0, 0])
    segmentMeshes.push({ mesh, to, radius })
  }

  segment('neck', 'head', 0.043, geometry.connector)
  shape(groups.head, jointSelection('head'), geometry.head, [1, 1, 1], [0, 0, 0])
  for (const side of sides) {
    const sign = side === 'left' ? 1 : -1
    jointShape('head', [0.013, 0.024, 0.014], [0.076 * sign, 0.073, -0.011]).rotation.z =
      -sign * 0.15
    segment(`${side}Clavicle`, `${side}Shoulder`, 0.05, geometry.connector)
    segment(`${side}Shoulder`, `${side}Elbow`, 0.054, geometry.shoulder)
    jointShape(`${side}Shoulder`, [0.049, 0.045, 0.047], [0, 0.003, 0])
    segment(`${side}Elbow`, `${side}Wrist`, 0.042, geometry.forearm)
    jointShape(`${side}Elbow`, [0.038, 0.044, 0.039], [0, 0, -0.005])
    segment(`${side}Hip`, `${side}Knee`, 0.084, geometry.thigh)
    jointShape(`${side}Hip`, [0.072, 0.07, 0.078], [0, -0.012, -0.018])
    segment(`${side}Knee`, `${side}Ankle`, 0.058, geometry.calf)
    jointShape(`${side}Knee`, [0.049, 0.049, 0.041], [0, 0, 0.015])
    shape(
      groups[`${side}Ankle`],
      jointSelection(`${side}Ankle`),
      geometry.heel,
      [1, 1, 1],
      [0, 0, 0],
    )
    shape(groups[`${side}Toe`], jointSelection(`${side}Toe`), geometry.toe, [1, 1, 1], [0, 0, 0])
    shape(
      groups[`${side}Wrist`],
      jointSelection(`${side}Wrist`),
      geometry.palm,
      [1, 1, 1],
      [0, 0, 0],
    )
    fingerGroups[side] = {} as Record<FingerName, THREE.Group[]>
    for (const finger of fingerNames) {
      const { offset, lengths, bind } = getFingerLayout(side, finger)
      const base = new THREE.Group()
      base.position.set(...offset)
      setSceneRotation(base, bind)
      groups[`${side}Wrist`].add(base)
      const joints = (fingerGroups[side][finger] = phalanges.map(() => new THREE.Group()))
      base.add(joints[0]!)
      for (const index of phalanges) {
        const group = joints[index]!
        const next = joints[index + 1] ?? new THREE.Group()
        const length = lengths[index]
        const radius =
          (finger === 'thumb' ? 0.0102 : finger === 'pinky' ? 0.0073 : 0.0088) * (1 - index * 0.115)
        const selection: SceneSelection = {
          kind: 'finger',
          figureId: initial.id,
          side,
          finger,
          segment: index,
        }
        next.position.y = -length
        group.add(next)
        shape(group, selection, geometry.digit, [radius, length, radius], [0, 0, 0])
        shape(group, selection, sphere, [radius * 0.85, radius * 0.79, radius * 0.89], [0, 0, 0])
        if (index === 2)
          shape(next, selection, sphere, [radius * 0.76, radius * 0.91, radius * 0.76], [0, 0, 0])
        selectionMark(group, selection, 0.009)
        skeletonNode(group, selection, colors[side], 0.007)
        skeletonLink(group, next, selection, colors[side], 0.005)
        if (index === 0) skeletonLink(groups[`${side}Wrist`], group, selection, colors[side], 0.005)
      }
    }
  }
  const layout = getSceneJointLayout(initial)
  for (const joint of sceneJointNames) {
    const parent = layout[joint].parent
    if (parent)
      skeletonLink(groups[parent], groups[joint], jointSelection(joint), colorFor(joint), 0.012)
    const isSmall = joint.endsWith('Toe') || joint.endsWith('Clavicle')
    selectionMark(groups[joint], jointSelection(joint), isSmall ? 0.016 : 0.026)
    skeletonNode(
      groups[joint],
      jointSelection(joint),
      colorFor(joint),
      joint === 'head' ? 0.067 : isSmall ? 0.013 : 0.022,
    )
  }

  const bonePosition = new THREE.Vector3()
  const rootRotation = new THREE.Quaternion()
  const segmentDirection = new THREE.Vector3()
  function update(figure: SceneFigure, mode: SceneRenderMode) {
    assembly.visible = figure.visible
    if (!figure.visible) return
    rig.update(figure)
    const joints = getSceneJointLayout(figure)
    root.getWorldQuaternion(rootRotation).invert()
    for (const [index, joint] of torsoJoints.entries()) {
      const bone = torsoBones[index]!
      bone.position.copy(root.worldToLocal(groups[joint].getWorldPosition(bonePosition)))
      groups[joint].getWorldQuaternion(bone.quaternion).premultiply(rootRotation)
      bone.scale.y = figure.proportions.torso
      bone.updateWorldMatrix(false, false)
    }
    torso.updateMatrixWorld(true)
    for (const { mesh, to, radius } of segmentMeshes) {
      segmentDirection.set(...joints[to].offset)
      mesh.scale.set(radius, segmentDirection.length(), radius)
      mesh.quaternion.setFromUnitVectors(up, segmentDirection.normalize().negate())
    }
    for (const side of sides) {
      for (const finger of fingerNames)
        for (const index of phalanges)
          setSceneRotation(fingerGroups[side][finger][index]!, figure.hands[side][finger][index])
    }
    for (const { mesh, material } of body) {
      mesh.visible = mode !== 'skeleton'
      mesh.material = mode === 'depth' ? resources.depth : material
    }
    skeleton.visible = mode === 'skeleton'
    if (skeleton.visible) {
      for (const { mesh, source, radius } of nodes) {
        source.getWorldPosition(mesh.position)
        mesh.scale.setScalar(radius * figure.scale)
        if (source.name === 'head')
          mesh.position.add(
            new THREE.Vector3(0, 0.08 * figure.scale, 0).applyQuaternion(
              source.getWorldQuaternion(new THREE.Quaternion()),
            ),
          )
      }
      for (const { mesh, from, to, radius } of links) {
        const a = from.getWorldPosition(new THREE.Vector3())
        const b = to.getWorldPosition(new THREE.Vector3())
        const delta = a.clone().sub(b)
        mesh.position.copy(a.lerp(b, 0.5))
        mesh.scale.set(radius * figure.scale, delta.length(), radius * figure.scale)
        mesh.quaternion.setFromUnitVectors(up, delta.normalize())
      }
    }
  }

  function showSelection(selection: SceneSelection | null, editing: boolean, locked: boolean) {
    for (const mesh of selectionMarkers) {
      const marker = mesh.userData.selection as SceneSelection
      const isActive = selection?.kind !== 'prop' && selection?.figureId === initial.id
      const isHand =
        selection?.kind === 'finger' && marker.kind === 'finger' && selection.side === marker.side
      mesh.visible = editing && !locked && isActive && (marker.kind === 'figure' || isHand)
      const isSelected =
        marker.kind === 'figure' && selection?.kind === 'figure'
          ? marker.joint === selection.joint
          : marker.kind === 'finger' &&
            selection?.kind === 'finger' &&
            marker.side === selection.side &&
            marker.finger === selection.finger &&
            marker.segment === selection.segment
      mesh.material = isSelected ? highlight : resources.marker
    }
  }

  function pickable(mode: SceneRenderMode) {
    if (!assembly.visible) return { markers: [], visual: [] }
    return {
      markers: selectionMarkers.filter((marker) => marker.visible),
      visual: mode === 'skeleton' ? skeletonMeshes : body.map(({ mesh }) => mesh),
    }
  }

  return {
    ...rig,
    assembly,
    update,
    showSelection,
    pickable,
    fingerGroups,
    dispose: () => torso.skeleton.dispose(),
  }
}

export function createSceneProp(initial: SceneProp, resources: Resources) {
  const object = new THREE.Group()
  const parts = resources.props.build(initial.kind, getScenePropSurface(initial))
  const materials = parts.map((mesh) => mesh.material)
  for (const mesh of parts) {
    mesh.userData.selection = { kind: 'prop', propId: initial.id } satisfies SceneSelection
    mesh.castShadow = true
    mesh.receiveShadow = true
    object.add(mesh)
  }

  function update(prop: SceneProp, mode: SceneRenderMode) {
    applyScenePropTransform(object, prop)
    for (const [index, part] of parts.entries())
      part.material = mode === 'depth' ? resources.depth : materials[index]!
  }
  return { object, parts, kind: initial.kind, update }
}
