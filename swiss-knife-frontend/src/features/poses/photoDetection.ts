import type { Side } from './sceneTypes.ts'

export const photoBodyConnections = [
  [7, 2],
  [2, 0],
  [0, 5],
  [5, 8],
  [11, 12],
  [11, 13],
  [13, 15],
  [12, 14],
  [14, 16],
  [11, 23],
  [12, 24],
  [23, 24],
  [23, 25],
  [25, 27],
  [27, 29],
  [29, 31],
  [24, 26],
  [26, 28],
  [28, 30],
  [30, 32],
] as const

export const photoHandConnections = [
  [0, 1],
  [1, 2],
  [2, 3],
  [3, 4],
  [0, 5],
  [5, 6],
  [6, 7],
  [7, 8],
  [5, 9],
  [9, 10],
  [10, 11],
  [11, 12],
  [9, 13],
  [13, 14],
  [14, 15],
  [15, 16],
  [13, 17],
  [17, 18],
  [18, 19],
  [19, 20],
  [17, 0],
] as const

export interface PhotoPoint {
  x: number
  y: number
  z: number
  visibility?: number
  presence?: number
}

export interface DetectedHand {
  image: PhotoPoint[]
  world: PhotoPoint[]
  side?: Side
  score: number
}

export interface DetectedPerson {
  id: number
  image: PhotoPoint[]
  world: PhotoPoint[]
  hands: Partial<Record<Side, DetectedHand>>
  uncertainHands: Side[]
}

export interface PosePhotoResult {
  width: number
  height: number
  people: DetectedPerson[]
  hands: DetectedHand[]
  partial: boolean
}

export type PosePhotoResponse =
  | { type: 'loading' | 'detecting' }
  | { type: 'result'; data: PosePhotoResult }
  | { type: 'error'; message: string }

const minimumVisibility = 0.55
const sides = ['left', 'right'] as const
const bodyHand = { left: [15, 19], right: [16, 20] } as const

export function visiblePhotoPoint(point: PhotoPoint | undefined): point is PhotoPoint {
  return Boolean(
    point &&
    Number.isFinite(point.x) &&
    Number.isFinite(point.y) &&
    Number.isFinite(point.z) &&
    point.x >= 0 &&
    point.x <= 1 &&
    point.y >= 0 &&
    point.y <= 1 &&
    (point.visibility ?? 1) >= minimumVisibility &&
    (point.presence ?? 1) >= minimumVisibility,
  )
}

function photoDistance(a: PhotoPoint, b: PhotoPoint, aspect: number) {
  return Math.hypot((a.x - b.x) * aspect, a.y - b.y)
}

/** Each hand and wrist can be paired once, with anatomical side as a tie-breaker. */
export function associatePhotoHands(
  people: DetectedPerson[],
  hands: DetectedHand[],
  aspect: number,
) {
  const candidates = people
    .flatMap((person) => {
      const shoulders = [person.image[11], person.image[12]]
      const shoulderWidth =
        shoulders[0] && shoulders[1] ? photoDistance(shoulders[0], shoulders[1], aspect) : 0.15
      const threshold = Math.max(0.035, Math.min(0.11, shoulderWidth * 0.55))
      return sides.flatMap((side) => {
        const [wristIndex, indexIndex] = bodyHand[side]
        const wrist = person.image[wristIndex]
        if (!visiblePhotoPoint(wrist)) return []
        const index = person.image[indexIndex]
        return hands.flatMap((hand) => {
          const handWrist = hand.image[0]
          if (!handWrist || hand.world.length !== 21) return []
          const distance = photoDistance(wrist, handWrist, aspect)
          if (distance > threshold) return []
          const indexDistance =
            visiblePhotoPoint(index) && hand.image[8]
              ? photoDistance(index, hand.image[8], aspect)
              : 0
          const mismatch = hand.side && hand.side !== side ? threshold * hand.score * 0.13 : 0
          return [
            {
              person,
              side,
              hand,
              cost: distance * 0.82 + indexDistance * 0.18 + mismatch,
              threshold,
            },
          ]
        })
      })
    })
    .sort((a, b) => a.cost - b.cost)
  const assigned = new Set<DetectedHand>()
  for (const candidate of candidates) {
    const { person, side, hand, cost, threshold } = candidate
    if (assigned.has(hand) || person.hands[side]) continue
    const ambiguous = candidates.some(
      (other) =>
        other !== candidate &&
        other.cost <= cost + threshold * 0.13 &&
        ((other.person === person && other.side === side) || other.hand === hand),
    )
    if (
      ambiguous ||
      cost > threshold * 0.66 ||
      hand.score < 0.75 ||
      hand.image.some((point) => point.x < 0 || point.x > 1 || point.y < 0 || point.y > 1)
    ) {
      person.uncertainHands.push(side)
    }
    person.hands[side] = hand
    assigned.add(hand)
  }
  return people
}

const reviewGroups = [
  { label: '头部', joints: [0, 7, 8] },
  { label: '左臂', joints: [11, 13, 15] },
  { label: '右臂', joints: [12, 14, 16] },
  { label: '骨盆', joints: [23, 24] },
  { label: '左腿与脚', joints: [25, 27, 29, 31] },
  { label: '右腿与脚', joints: [26, 28, 30, 32] },
]

export function photoReviewAreas(person: DetectedPerson) {
  const areas = reviewGroups
    .filter(({ joints }) => joints.some((index) => !visiblePhotoPoint(person.image[index])))
    .map(({ label }) => label)
  for (const side of sides) {
    if (!person.hands[side] || person.uncertainHands.includes(side))
      areas.push(side === 'left' ? '左手手指' : '右手手指')
  }
  return areas
}
