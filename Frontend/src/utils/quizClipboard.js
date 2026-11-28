/**
 * Best-effort UI copy/paste restriction. Browsers expose clipboard *text*, not
 * a trustworthy originating website. Browser devtools and scripts can bypass
 * UI controls; this must NEVER be used for grading or security decisions.
 */
export function createQuestionClipboardGuard(now = () => Date.now()) {
  let copied = null
  const maxAgeMs = 10 * 60 * 1000
  return {
    copyFromQuestion(questionId, text) {
      if (!String(text || '').length) return false
      copied = { questionId: String(questionId), text: String(text), at: now() }
      return true
    },
    canPasteIntoQuestion(questionId, clipboardText) {
      return Boolean(copied && copied.questionId === String(questionId) &&
        copied.text === clipboardText && now() - copied.at >= 0 && now() - copied.at <= maxAgeMs)
    },
    clear() { copied = null },
  }
}
