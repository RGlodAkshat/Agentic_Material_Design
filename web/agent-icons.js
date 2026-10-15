const paths={
  plus:'<path d="M12 5v14M5 12h14"/>',
  search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
  more:'<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
  edit:'<path d="m14 5 5 5M4 20l4-1L20 7a2.1 2.1 0 0 0-3-3L5 16l-1 4Z"/>',
  trash:'<path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/>',
  file:'<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6Zm0 0v6h6M8 13h8M8 17h6"/>',
  book:'<path d="M12 5v16M3 3h5a4 4 0 0 1 4 2 4 4 0 0 1 4-2h5v16h-5a4 4 0 0 0-4 2 4 4 0 0 0-4-2H3V3Z"/>',
  layers:'<path d="m12 3 10 6-10 6L2 9l10-6Zm-9 11 9 5 9-5M3 18l9 5 9-5"/>',
  tools:'<path d="M14 6a5 5 0 0 0 5 6l-9 9-4-4 9-9a5 5 0 0 1-1-6l3 3 3-3a5 5 0 0 1-6 4Z"/>',
  attach:'<path d="m8 12 6-6a3 3 0 0 1 4 4l-9 9a5 5 0 0 1-7-7l10-10a3 3 0 0 1 4 4L6 16a1 1 0 0 1-2-2l9-9"/>',
  run:'<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v7c0 4 16 4 16 0V5M4 12v7c0 4 16 4 16 0v-7"/>',
  chat:'<path d="M21 11a9 9 0 0 1-9 9 11 11 0 0 1-4-1l-5 2 2-5a9 9 0 1 1 16-5Z"/>',
  send:'<path d="m22 2-7 20-4-9-9-4L22 2ZM11 13 22 2"/>',
  close:'<path d="m6 6 12 12M18 6 6 18"/>',
  copy:'<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V3H3v13h5"/>',
  menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
  flask:'<path d="M9 2h6M10 2v7L4 19a2 2 0 0 0 2 3h12a2 2 0 0 0 2-3L14 9V2M8 14h8"/>',
  arrow:'<path d="m6 10 6 6 6-6"/>'
};
export function icon(name){return '<svg class="agent-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(paths[name]||paths.chat)+'</svg>'}
export function paintIcons(root=document){for(const node of root.querySelectorAll('[data-icon]'))node.innerHTML=icon(node.dataset.icon)}
