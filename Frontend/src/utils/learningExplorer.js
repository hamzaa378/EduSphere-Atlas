/** Course learning explorer: uses only the authenticated, server-filtered path. */
const clean = value => String(value ?? '').toLocaleLowerCase().trim()

export function moduleProgress(module) {
  const lessons = Array.isArray(module?.lessons) ? module.lessons : []
  const completed = lessons.filter(lesson => lesson.completed === true).length
  return { completed, total: lessons.length, percent: lessons.length ? Math.round(100 * completed / lessons.length) : 0 }
}

export function moduleState(module, instructor = false) {
  if (instructor) return module?.status === 'DRAFT' ? 'draft' : 'published'
  if (module?.locked) return 'locked'
  const { completed, total } = moduleProgress(module)
  if (!module?.lessons_truncated && total > 0 && completed === total) return 'completed'
  if (completed > 0) return 'in-progress'
  return 'not-started'
}

export function exploreModules(modules, { query = '', filter = 'all', instructor = false } = {}) {
  const term = clean(query).slice(0, 160)
  return (Array.isArray(modules) ? modules : []).filter(module => {
    if (filter !== 'all' && filter !== moduleState(module, instructor)) return false
    if (!term) return true
    const fields = [module.title, module.description, module.outcome_label]
    // Locked lesson contents are intentionally excluded from searchable text.
    if (!module.locked) for (const lesson of (module.lessons || [])) fields.push(lesson.title, lesson.body)
    return fields.some(value => clean(value).includes(term))
  })
}

export function nextLesson(modules) {
  for (const module of Array.isArray(modules) ? modules : []) {
    if (module.locked || module.status !== 'PUBLISHED') continue
    const lesson = (module.lessons || []).find(item => !item.completed)
    if (lesson) return { moduleId: module.module_id, moduleTitle: module.title, lessonId: lesson.lesson_id, lessonTitle: lesson.title }
  }
  return null
}

// CSV values are always quoted and spreadsheet formulas are neutralized.
export function csvCell(value) {
  let s = String(value ?? '').replace(/\r\n?/g, '\n').slice(0, 4000)
  if (/^\s*[=+@\-\t\r]/.test(s)) s = "'" + s
  return `"${s.replace(/"/g, '""')}"`
}
export function learningSyllabusCsv(modules, { instructor = false } = {}) {
  const rows = [['Module', 'Module status', 'Outcome', 'Lesson', 'Completion', 'Prerequisite module ID']]
  for (const module of (Array.isArray(modules) ? modules : []).slice(0, 100)) {
    // Server excludes non-published modules for students; do not export locked lesson titles.
    if (!instructor && module.status !== 'PUBLISHED') continue
    const lessons = module.locked && !instructor ? [] : (module.lessons || []).slice(0, 5000)
    if (!lessons.length) rows.push([module.title, moduleState(module,instructor), module.outcome_label, '', '', module.prerequisite_module_id])
    for (const lesson of lessons) rows.push([module.title, moduleState(module,instructor), module.outcome_label, lesson.title, instructor ? '' : (lesson.completed ? 'Completed' : 'Not completed'), module.prerequisite_module_id])
  }
  return '\uFEFF' + rows.map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n'
}
