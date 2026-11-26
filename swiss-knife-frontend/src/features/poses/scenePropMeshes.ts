import * as THREE from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import type { ScenePropKind, Vec3 } from './sceneTypes.ts'

const up = new THREE.Vector3(0, 1, 0)

export function createPropMeshes() {
  const box = new RoundedBoxGeometry(1, 1, 1, 3, 0.09)
  const sphere = new THREE.SphereGeometry(1, 24, 16)
  const cylinder = new THREE.CylinderGeometry(1, 1, 1, 24)
  const rim = new THREE.TorusGeometry(1, 0.07, 8, 40)
  const umbrella = new THREE.LatheGeometry(
    [
      [0.432, 0.655],
      [0.342, 0.74],
      [0.252, 0.795],
      [0.165, 0.833],
      [0.08, 0.855],
      [0.002, 0.86],
    ].map(([x, y]) => new THREE.Vector2(x, y)),
    48,
  )
  const fanShape = new THREE.Shape()
  fanShape.moveTo(0, 0.052)
  fanShape.absarc(0, 0, 0.279, Math.PI * 0.415, Math.PI * 0.585, false)
  fanShape.lineTo(0, 0.052)
  const fanPanel = new THREE.ExtrudeGeometry(fanShape, {
    depth: 0.004,
    bevelEnabled: false,
    curveSegments: 10,
  })
  const material = (color: number, params: THREE.MeshStandardMaterialParameters = {}) =>
    new THREE.MeshStandardMaterial({ color, roughness: 0.64, ...params })
  const materials = {
    ceramic: material(0xadb4b0),
    timber: material(0xa28465),
    graphite: material(0x3c4548),
    teal: material(0x496e6d),
    cloth: material(0x668c87, { side: THREE.DoubleSide }),
    darkTeal: material(0x486d69, { side: THREE.DoubleSide }),
    paleCloth: material(0x9ab3ab),
    amber: material(0xb89566),
    paper: material(0xe1dccd),
    white: material(0xeae5d9),
    iris: material(0x566a62),
    screen: material(0x526b72, { roughness: 0.33 }),
    glass: material(0xc4dde1, {
      roughness: 0.26,
      transparent: true,
      opacity: 0.4,
      depthWrite: false,
    }),
    tinted: material(0x415354, { roughness: 0.36 }),
    stem: material(0x5e7651),
    petal: material(0xc27e72),
    flowerCenter: material(0xb28b57),
  }

  function build(kind: ScenePropKind, surface: number) {
    const parts: THREE.Mesh[] = []
    function shape(
      geometry: THREE.BufferGeometry,
      size: Vec3,
      position: Vec3,
      material: THREE.Material,
    ) {
      const mesh = new THREE.Mesh(geometry, material)
      mesh.scale.set(...size)
      mesh.position.set(...position)
      parts.push(mesh)
      return mesh
    }
    function block(size: Vec3, position: Vec3, material = materials.ceramic) {
      return shape(box, size, position, material)
    }
    function oval(size: Vec3, position: Vec3, material: THREE.Material) {
      return shape(sphere, size, position, material)
    }
    function rod(from: Vec3, to: Vec3, radius: number, material: THREE.Material) {
      const direction = new THREE.Vector3(...to).sub(new THREE.Vector3(...from))
      const position = new THREE.Vector3(...from).addScaledVector(direction, 0.5)
      const mesh = shape(
        cylinder,
        [radius, direction.length(), radius],
        position.toArray(),
        material,
      )
      mesh.quaternion.setFromUnitVectors(up, direction.normalize())
      return mesh
    }
    switch (kind) {
      case 'chair':
        block([0.43, 0.045, 0.43], [0, surface - 0.0225, 0.045], materials.timber)
        block([0.43, 0.43, 0.035], [0, 0.67, -0.15], materials.timber)
        for (const x of [-0.17, 0.17])
          for (const z of [-0.12, 0.22])
            block([0.035, 0.43, 0.035], [x, 0.215, z], materials.graphite)
        break
      case 'table':
        block([1.08, 0.05, 0.63], [0, surface - 0.025, 0], materials.timber)
        for (const x of [-0.46, 0.46])
          for (const z of [-0.245, 0.245])
            block([0.055, 0.7, 0.055], [x, 0.35, z], materials.graphite)
        break
      case 'step':
        block([0.64, surface, 0.43], [0, surface * 0.5, 0])
        break
      case 'bench':
        block([1.07, 0.055, 0.37], [0, surface - 0.0275, 0], materials.timber)
        for (const x of [-0.425, 0.425]) {
          block([0.056, surface - 0.045, 0.285], [x, (surface - 0.045) / 2, 0], materials.graphite)
        }
        break
      case 'stool':
        shape(cylinder, [0.172, 0.04, 0.172], [0, surface - 0.02, 0], materials.timber)
        for (const angle of [0, (Math.PI * 2) / 3, (Math.PI * 4) / 3]) {
          rod(
            [0.17 * Math.cos(angle), 0.018, 0.17 * Math.sin(angle)],
            [0.111 * Math.cos(angle), surface - 0.036, 0.111 * Math.sin(angle)],
            0.017,
            materials.graphite,
          )
        }
        break
      case 'eyes':
        for (const x of [-0.032, 0.032]) {
          oval([0.015, 0.0075, 0.008], [x, 0, -0.004], materials.white)
          oval([0.0051, 0.0051, 0.0017], [x, 0, 0.004], materials.iris)
          oval([0.00225, 0.00225, 0.0006], [x, 0, 0.0055], materials.graphite)
        }
        break
      case 'glasses':
      case 'sunglasses': {
        const sun = kind === 'sunglasses'
        const frame = sun ? materials.graphite : materials.amber
        for (const side of [-1, 1]) {
          shape(rim, [0.031, 0.023, 0.016], [side * 0.037, 0, 0], frame)
          oval(
            [0.029, 0.0215, 0.0026],
            [side * 0.037, 0, 0.0005],
            sun ? materials.tinted : materials.glass,
          )
          rod([side * 0.067, 0.006, 0], [side * 0.076, 0.005, -0.059], 0.0026, frame)
          rod([side * 0.076, 0.005, -0.059], [side * 0.073, -0.003, -0.109], 0.0023, frame)
        }
        rod([-0.009, 0.007, 0], [0.009, 0.007, 0], 0.00205, frame)
        break
      }
      case 'umbrella':
        shape(umbrella, [1, 1, 1], [0, 0, 0], materials.cloth)
        rod([0, -0.088, 0], [0, 0.897, 0], 0.0056, materials.graphite)
        rod([0, -0.082, 0], [0, 0.052, 0], 0.014, materials.timber)
        for (let i = 0; i < 8; i++) {
          const angle = (Math.PI * i) / 4
          const x = Math.cos(angle)
          const z = Math.sin(angle)
          rod([0, 0.841, 0], [x * 0.338, 0.734, z * 0.338], 0.0023, materials.darkTeal)
          rod(
            [x * 0.338, 0.734, z * 0.338],
            [x * 0.429, 0.65, z * 0.429],
            0.0023,
            materials.darkTeal,
          )
        }
        oval([0.009, 0.017, 0.009], [0, 0.888, 0], materials.graphite)
        break
      case 'fan':
        for (let i = -2; i <= 2; i++) {
          const panel = shape(
            fanPanel,
            [1, 1, 1],
            [0, 0, 0],
            i % 2 ? materials.paleCloth : materials.teal,
          )
          panel.rotation.z = i * Math.PI * 0.17
        }
        for (let i = -3; i <= 3; i++) {
          const angle = Math.PI / 2 + i * Math.PI * 0.13
          const end: Vec3 = [0.276 * Math.cos(angle), 0.276 * Math.sin(angle), 0.008]
          rod([0, -0.018, 0.008], end, 0.0031, materials.timber)
        }
        oval([0.012, 0.012, 0.007], [0, 0, 0.008], materials.amber)
        break
      case 'book':
        block([0.171, 0.239, 0.033], [0.066, 0.095, 0], materials.paper)
        for (const z of [-0.02, 0.02])
          block([0.183, 0.249, 0.005], [0.064, 0.095, z], materials.teal)
        block([0.019, 0.249, 0.045], [-0.028, 0.095, 0], materials.teal)
        block([0.096, 0.04, 0.002], [0.069, 0.146, 0.023], materials.amber)
        break
      case 'phone':
        block([0.073, 0.151, 0.011], [0, 0.037, 0], materials.graphite)
        block([0.067, 0.139, 0.003], [0, 0.039, 0.006], materials.screen)
        block([0.025, 0.004, 0.0015], [0, 0.103, 0.008], materials.graphite)
        block([0.023, 0.022, 0.003], [-0.019, 0.09, -0.007], materials.teal)
        oval([0.004, 0.004, 0.002], [-0.021, 0.093, -0.009], materials.graphite)
        break
      case 'camera':
        block([0.154, 0.09, 0.052], [0.02, 0.026, 0], materials.graphite)
        block([0.064, 0.023, 0.045], [0.018, 0.076, 0], materials.graphite)
        block([0.028, 0.069, 0.009], [-0.047, 0.023, 0.028], materials.teal)
        rod([0.025, 0.025, 0.022], [0.025, 0.025, 0.071], 0.032, materials.graphite)
        rod([0.025, 0.025, 0.069], [0.025, 0.025, 0.076], 0.025, materials.screen)
        oval([0.01, 0.006, 0.01], [-0.032, 0.076, 0.001], materials.amber)
        break
      case 'flower':
        rod([0, -0.1, 0], [-0.017, 0.162, 0.013], 0.004, materials.stem)
        rod([-0.017, 0.162, 0.013], [0.005, 0.342, 0.03], 0.0035, materials.stem)
        oval([0.026, 0.065, 0.005], [-0.036, 0.09, 0.012], materials.stem).rotation.z = 0.66
        oval([0.024, 0.06, 0.005], [0.014, 0.153, 0.021], materials.stem).rotation.z = -0.69
        for (let i = 0; i < 8; i++) {
          const angle = (Math.PI * i) / 4
          oval(
            [0.023, 0.041, 0.008],
            [0.005 + Math.cos(angle) * 0.035, 0.342 + Math.sin(angle) * 0.035, 0.034],
            materials.petal,
          ).rotation.z = angle - Math.PI / 2
        }
        oval([0.022, 0.022, 0.012], [0.005, 0.342, 0.043], materials.flowerCenter)
        break
      case 'bag':
        block([0.282, 0.226, 0.098], [0, -0.185, 0], materials.teal)
        block([0.269, 0.111, 0.016], [0, -0.131, 0.052], materials.paleCloth)
        shape(rim, [0.093, 0.071, 0.04], [0, -0.071, 0.007], materials.timber)
        block([0.023, 0.018, 0.005], [0, -0.176, 0.062], materials.amber)
        break
    }
    return parts
  }

  function dispose() {
    for (const geometry of [box, sphere, cylinder, rim, umbrella, fanPanel]) geometry.dispose()
    for (const material of Object.values(materials)) material.dispose()
  }
  return { build, dispose }
}
