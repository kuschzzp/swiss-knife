import { onUnmounted, ref } from 'vue'
import type { PosePhotoResult } from './PosePhotoImport.vue'
import type { HandPose, SceneFigure, ScenePoseDocument, Side } from './sceneTypes'

interface PhotoEditor {
  replaceScene(scene: ScenePoseDocument): void
  addExtractedScene(scene: ScenePoseDocument): boolean
  applyExtractedFigure(figure: SceneFigure): boolean
  applyExtractedHand(hand: HandPose, side?: Side, sourceSide?: Side): boolean
}

export function applyPresetToEditor(editor: PhotoEditor, scene: ScenePoseDocument) {
  const [figure] = scene.figures
  if (scene.asset?.kind === 'hand' && figure) {
    const side = scene.asset.side
    return editor.applyExtractedHand(figure.hands[side], undefined, side)
  }
  if (scene.figures.length === 1 && figure) return editor.applyExtractedFigure(figure)
  return editor.addExtractedScene(scene)
}

export function applyPhotoToEditor(editor: PhotoEditor, result: PosePhotoResult) {
  const { scene, placement, figureIndex, sourceHand, targetHand } = result
  if (placement === 'replace') {
    editor.replaceScene(scene)
    return true
  }
  if (placement === 'append') return editor.addExtractedScene(scene)
  const figure = scene.figures[figureIndex]
  if (!figure) throw new Error('请重新选择提取的人物。')
  if (placement === 'figure') return editor.applyExtractedFigure(figure)
  return editor.applyExtractedHand(figure.hands[sourceHand], targetHand, sourceHand)
}

export function usePosePhotoReference() {
  const referenceImage = ref<string>()
  const referenceNotes = ref<string[]>([])

  function clearPhotoReference() {
    if (referenceImage.value) URL.revokeObjectURL(referenceImage.value)
    referenceImage.value = undefined
    referenceNotes.value = []
  }

  function setPhotoReference(image: File, notes: string[]) {
    clearPhotoReference()
    referenceImage.value = URL.createObjectURL(image)
    referenceNotes.value = notes
  }

  onUnmounted(clearPhotoReference)
  return { referenceImage, referenceNotes, clearPhotoReference, setPhotoReference }
}
