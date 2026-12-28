export default defineAppConfig({
  ui: {
    colors: { primary: 'indigo', neutral: 'zinc' },
    modal: { slots: { footer: 'justify-end' } },
    slideover: { slots: { footer: 'justify-end' } },
    tabs: {
      // Too many tabs for the screen scroll instead of losing their names.
      slots: { root: 'max-w-full', list: 'overflow-x-auto overflow-y-hidden [scrollbar-width:none]', trigger: 'shrink-0' },
      variants: { variant: { link: { content: 'pt-4' } } },
      // Inside the list, which now cuts off what is below it.
      compoundVariants: [{ orientation: 'horizontal' as const, variant: 'link' as const, class: { indicator: 'bottom-0' } }]
    }
  }
})
