import * as THREE from 'three'

type Ring = [height: number, halfWidth: number, halfDepth: number, centerDepth?: number]

/** Rounded cross sections sculpt the silhouette. The angular samples share normals at the seam. */
function loft(rings: Ring[], detail?: (x: number, y: number, z: number, front: number) => number) {
  const profile = new THREE.CatmullRomCurve3(rings.map(([y, x, z]) => new THREE.Vector3(x, y, z)))
  const center = new THREE.CatmullRomCurve3(
    rings.map(([y, , , z = 0]) => new THREE.Vector3(0, y, z)),
  )
  const radial = 32
  const rows = (rings.length - 1) * 3
  const positions: number[] = []
  const indices: number[] = []
  for (let row = 0; row <= rows; row++) {
    const scale = profile.getPoint(row / rows)
    const offset = center.getPoint(row / rows).z
    for (let col = 0; col < radial; col++) {
      const angle = (col / radial) * Math.PI * 2
      const x = Math.cos(angle) * Math.max(0.0001, scale.x)
      const front = Math.sin(angle)
      const z = offset + front * Math.max(0.0001, scale.z)
      positions.push(x, scale.y, z + (detail?.(x, scale.y, z, front) ?? 0))
      if (row === rows) continue
      const a = row * radial + col
      const b = row * radial + ((col + 1) % radial)
      indices.push(a, a + radial, b, b, a + radial, b + radial)
    }
  }
  for (const [first, reverse] of [
    [0, false],
    [rows * radial, true],
  ] as const) {
    for (let col = 1; col < radial - 1; col++) {
      indices.push(first, first + col + Number(reverse), first + col + Number(!reverse))
    }
  }
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3))
  geometry.setIndex(indices)
  geometry.computeVertexNormals()
  return geometry
}

const bump = (value: number, center: number, range: number) =>
  Math.exp(-(((value - center) / range) ** 2))

const torsoHeights = [0, 0.13, 0.31, 0.56]

function createTorso() {
  const geometry = loft(
    [
      [-0.127, 0.026, 0.033, 0.011],
      [-0.105, 0.116, 0.087, -0.009],
      [-0.057, 0.167, 0.116, -0.011],
      [0.016, 0.16, 0.108, -0.008],
      [0.105, 0.128, 0.088],
      [0.188, 0.125, 0.084, 0.004],
      [0.272, 0.145, 0.103, 0.011],
      [0.346, 0.181, 0.105, 0.007],
      [0.412, 0.211, 0.091, -0.005],
      [0.453, 0.19, 0.076, -0.005],
      [0.487, 0.144, 0.066, -0.008],
      [0.53, 0.062, 0.051, -0.008],
      [0.567, 0.043, 0.045, -0.005],
    ],
    (x, y, _z, front) => {
      const chest = 0.02 * bump(y, 0.368, 0.073) * bump(Math.abs(x), 0.083, 0.067)
      const abdomen = 0.013 * bump(y, 0.151, 0.085) * bump(x, 0, 0.095)
      const shoulderBlade = 0.014 * bump(y, 0.37, 0.081) * bump(Math.abs(x), 0.098, 0.045)
      return front > 0 ? front ** 2 * (chest + abdomen) : -(front ** 2) * shoulderBlade
    },
  )
  const coordinates = geometry.getAttribute('position')
  const indices: number[] = []
  const weights: number[] = []
  for (let i = 0; i < coordinates.count; i++) {
    const y = coordinates.getY(i)
    let upper = torsoHeights.findIndex((height) => height > y)
    if (upper === -1) upper = torsoHeights.length - 1
    upper = Math.max(1, upper)
    const lower = upper - 1
    const t = THREE.MathUtils.smoothstep(y, torsoHeights[lower]!, torsoHeights[upper]!)
    indices.push(lower, upper, 0, 0)
    weights.push(1 - t, t, 0, 0)
  }
  geometry.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(indices, 4))
  geometry.setAttribute('skinWeight', new THREE.Float32BufferAttribute(weights, 4))
  return geometry
}

export function createFigureGeometry() {
  const torso = createTorso()
  const head = loft(
    [
      [-0.018, 0.005, 0.006, 0.019],
      [-0.007, 0.034, 0.038, 0.016],
      [0.021, 0.056, 0.054, 0.013],
      [0.057, 0.072, 0.067, 0.006],
      [0.094, 0.076, 0.071, 0.001],
      [0.13, 0.074, 0.075, -0.004],
      [0.161, 0.065, 0.068, -0.012],
      [0.185, 0.049, 0.05, -0.015],
      [0.204, 0.002, 0.002, -0.016],
    ],
    (x, y, _z, front) => {
      if (front <= 0) return 0
      const nose = 0.031 * bump(x, 0, 0.017) * bump(y, 0.066, 0.028)
      const sockets = 0.012 * bump(Math.abs(x), 0.032, 0.017) * bump(y, 0.093, 0.012)
      const brow = 0.009 * bump(Math.abs(x), 0.026, 0.032) * bump(y, 0.111, 0.014)
      const cheek = 0.014 * bump(Math.abs(x), 0.052, 0.022) * bump(y, 0.066, 0.028)
      const mouth = 0.008 * bump(x, 0, 0.032) * bump(y, 0.038, 0.013)
      return front ** 3 * (nose - sockets + brow + cheek + mouth)
    },
  )
  const shoulder = loft([
    [-1.065, 0.39, 0.46],
    [-1, 0.7, 0.73],
    [-0.76, 0.77, 0.83],
    [-0.46, 0.92, 0.96],
    [-0.23, 1.09, 1.06],
    [-0.08, 1.02, 0.95],
    [0.15, 0.19, 0.28],
  ])
  const forearm = loft([
    [-1.061, 0.36, 0.3],
    [-1, 0.62, 0.53],
    [-0.8, 0.68, 0.6],
    [-0.46, 0.94, 0.76],
    [-0.2, 1.07, 0.92],
    [-0.03, 0.89, 0.82],
    [0.116, 0.21, 0.27],
  ])
  const thigh = loft([
    [-1.07, 0.36, 0.39],
    [-1, 0.66, 0.63],
    [-0.79, 0.72, 0.73],
    [-0.44, 0.93, 0.92],
    [-0.16, 1.05, 1.08],
    [0.03, 0.93, 0.93],
    [0.14, 0.3, 0.33],
  ])
  const calf = loft([
    [-1.065, 0.49, 0.4],
    [-1, 0.62, 0.59],
    [-0.74, 0.65, 0.74],
    [-0.42, 0.95, 1.04, -0.13],
    [-0.24, 1.03, 1.07, -0.15],
    [-0.07, 0.84, 0.87],
    [0.14, 0.32, 0.42],
  ])
  const connector = loft([
    [-1.105, 0.26, 0.38],
    [-0.98, 0.75, 0.79],
    [-0.5, 0.89, 0.84],
    [-0.04, 1, 0.91],
    [0.095, 0.59, 0.57],
    [0.15, 0.09, 0.15],
  ])
  const palm = loft([
    [-0.103, 0.029, 0.012],
    [-0.089, 0.035, 0.018],
    [-0.063, 0.038, 0.025],
    [-0.034, 0.033, 0.025],
    [-0.012, 0.025, 0.021],
    [0.009, 0.02, 0.017],
    [0.021, 0.006, 0.009],
  ])
  const digit = loft([
    [-1.1, 0.38, 0.4],
    [-0.99, 0.77, 0.78],
    [-0.6, 0.83, 0.76],
    [-0.16, 0.94, 0.89],
    [0.035, 0.9, 0.9],
    [0.17, 0.26, 0.29],
  ])
  const heel = loft([
    [-0.115, 0.024, 0.02, -0.005],
    [-0.09, 0.044, 0.023, -0.032],
    [-0.037, 0.049, 0.024, -0.028],
    [0.014, 0.045, 0.036, -0.014],
    [0.05, 0.035, 0.042, -0.009],
    [0.076, 0.014, 0.03],
    [0.083, 0.003, 0.008],
  ]).rotateX(-Math.PI / 2)
  const toe = loft([
    [-0.066, 0.007, 0.006, -0.009],
    [-0.051, 0.035, 0.014, -0.014],
    [-0.024, 0.046, 0.02, -0.008],
    [0.009, 0.048, 0.023, -0.004],
    [0.032, 0.027, 0.017, -0.003],
    [0.043, 0.004, 0.006],
  ]).rotateX(-Math.PI / 2)
  return { torso, head, shoulder, forearm, thigh, calf, connector, palm, digit, heel, toe }
}
