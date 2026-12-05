/** Escape 只关闭浮层，不将鼠标操作切换为键盘导航，避免恢复焦点时误画轮廓。 */
export function installFocusModality(document: Document) {
  const root = document.documentElement
  const previous = root.getAttribute('data-focus-modality')
  const setMode = (mode: 'keyboard' | 'pointer') => root.setAttribute('data-focus-modality', mode)
  const pointer = () => setMode('pointer')
  const keyboard = (event: KeyboardEvent) => {
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return
    if (
      [
        'Tab',
        'Enter',
        ' ',
        'ArrowUp',
        'ArrowDown',
        'ArrowLeft',
        'ArrowRight',
        'Home',
        'End',
        'PageUp',
        'PageDown',
      ].includes(event.key)
    )
      setMode('keyboard')
  }

  // 首次键盘访问及辅助技术的程序化聚焦沿用可见焦点；鼠标与触控由 pointerdown 切换。
  setMode('keyboard')
  document.addEventListener('pointerdown', pointer, { capture: true, passive: true })
  document.addEventListener('keydown', keyboard, { capture: true })
  return () => {
    document.removeEventListener('pointerdown', pointer, { capture: true })
    document.removeEventListener('keydown', keyboard, { capture: true })
    if (previous === null) root.removeAttribute('data-focus-modality')
    else root.setAttribute('data-focus-modality', previous)
  }
}
