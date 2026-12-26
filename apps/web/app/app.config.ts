export default defineAppConfig({
  ui: {
    colors: { primary: 'indigo', neutral: 'zinc' },
    // Pages are flex columns: without this, tables shrink and cut off rows.
    table: { slots: { root: 'shrink-0' } }
  }
})
