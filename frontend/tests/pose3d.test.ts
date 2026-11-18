/** 三维姿势的安全边界：固定关节约束、镜像、持久化和撤销独立于WebGL测试。 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  createPoseState,
  mirrorPose,
  parsePoseDocument,
  posePresets,
  jointLimits,
  jointNames,
  clampRotation,
} from '../src/features/poses/poses.ts'
import { createPoseHistory } from '../src/features/poses/history.ts'
import { jointLayout, createMannequin } from '../src/features/poses/mannequin.ts'
import { Vector3 } from 'three'

test('所有三维预设都有完整独立的关节角度并能安全保存恢复', () => {
  assert.ok(posePresets.length >= 20)
  const first = createPoseState(),
    second = createPoseState()
  first.rotations.head.x = 10
  assert.equal(second.rotations.head.x, 0)
  for (const preset of posePresets) {
    const state = createPoseState(preset.id)
    const restored = parsePoseDocument(JSON.stringify(state))
    assert.deepEqual(restored.rotations, state.rotations)
    for (const joint of jointNames)
      for (const axis of ['x', 'y', 'z'] as const) {
        const [min, max] = jointLimits(joint, axis)
        assert.ok(
          state.rotations[joint][axis] >= min && state.rotations[joint][axis] <= max,
          `${preset.id} ${joint} ${axis}`,
        )
      }
  }
})
test('镜像是左右交换与空间反射，连续镜像两次不会丢失姿态', () => {
  for (const preset of posePresets) {
    const state = createPoseState(preset.id)
    assert.deepEqual(mirrorPose(mirrorPose(state)), state)
  }
})
test('导入拒绝非数值、越界及缺失关节，不执行外部内容', () => {
  const valid = createPoseState()
  assert.throws(() => parsePoseDocument('{'), SyntaxError)
  assert.throws(() => parsePoseDocument('x'.repeat(64001)), /64KB/)
  const missing = JSON.parse(JSON.stringify(valid))
  delete missing.rotations.head
  assert.throws(() => parsePoseDocument(JSON.stringify(missing)), /缺少关节/)
  const invalid = JSON.parse(JSON.stringify(valid))
  invalid.rotations.head.x = 'javascript:bad'
  assert.throws(() => parsePoseDocument(JSON.stringify(invalid)), /无效/)
  invalid.rotations.head.x = 10000
  assert.throws(() => parsePoseDocument(JSON.stringify(invalid)), /无效/)
  assert.equal(clampRotation('leftKnee', 'x', 999), 155)
  assert.equal(clampRotation('leftKnee', 'x', -10), 0)
})
test('撤销重做保存独立快照，新编辑会舍弃重做分支，并限制历史长度', () => {
  const state = createPoseState(),
    history = createPoseHistory(state, 2)
  state.yaw = 10
  history.commit(state)
  state.yaw = 20
  history.commit(state)
  state.yaw = 30
  history.commit(state)
  assert.equal(history.undo()?.yaw, 20)
  assert.equal(history.undo()?.yaw, 10)
  assert.equal(history.undo(), null)
  assert.equal(history.redo()?.yaw, 20)
  state.yaw = 45
  history.commit(state)
  assert.equal(history.canRedo, false)
  assert.equal(history.undo()?.yaw, 20)
})
test('骨骼拓扑只有一个根，所有关节都连接已有父节点，拖动不会改骨长', () => {
  const seen = new Set<string>()
  let roots = 0
  for (const joint of jointNames) {
    const entry = jointLayout[joint]
    if (entry.parent) assert.ok(seen.has(entry.parent))
    else roots++
    assert.ok(entry.offset.every(Number.isFinite))
    seen.add(joint)
  }
  assert.equal(roots, 1)
  const figure = createMannequin()
  for (const preset of posePresets) {
    const state = createPoseState(preset.id)
    state.bodyScale = 0.8
    figure.update(state)
    for (const joint of jointNames) {
      const parent = jointLayout[joint].parent
      if (!parent) continue
      const a = figure.root.getObjectByName(joint)!.getWorldPosition(new Vector3())
      const b = figure.root.getObjectByName(parent)!.getWorldPosition(new Vector3())
      const expected = Math.hypot(...jointLayout[joint].offset) * state.bodyScale
      assert.ok(Math.abs(a.distanceTo(b) - expected) < 1e-8, `${preset.id} ${joint} 骨长应固定`)
    }
  }
  const state = createPoseState()
  state.skeleton = true
  figure.update(state)
  assert.equal(figure.skeleton.visible, true)
  state.skeleton = false
  figure.update(state)
  assert.equal(figure.skeleton.visible, false)
})
