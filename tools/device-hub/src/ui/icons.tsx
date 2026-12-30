/** All icons are drawn on a 16 x 16 grid with a 1.5 line. Config files name an icon by its key here. */
export const icons: Record<string, string> = {
  down: '<path d="m4.5 6.5 3.5 3.5 3.5-3.5"/>', right: '<path d="m6.5 4.5 3.5 3.5-3.5 3.5"/>', back: '<path d="M10.5 3 5 8l5.5 5"/>',
  check: '<path d="m3.5 8.5 3 3 6-7"/>', close: '<path d="m4 4 8 8M12 4l-8 8"/>', plus: '<path d="M8 3v10M3 8h10"/>', warning: '<path d="M8 2.5 1.8 13.2h12.4zM8 6.5v3M8 11.3v.1"/>',
  clock: '<circle cx="8" cy="8" r="5.8"/><path d="M8 4.8V8l2.2 1.4"/>', question: '<circle cx="8" cy="8" r="5.8"/><path d="M6.3 6.4a1.8 1.8 0 1 1 2.4 1.7c-.5.2-.7.5-.7 1M8 11v.1"/>',
  globe: '<circle cx="8" cy="8" r="6"/><path d="M2 8h12M8 2c4 4 4 8 0 12M8 2C4 6 4 10 8 14"/>',
  search: '<circle cx="7" cy="7" r="4.3"/><path d="m10.3 10.3 3.2 3.2"/>', columns: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M6 3v10M10 3v10"/>',
  overview: '<rect x="2.5" y="2.5" width="4.5" height="4.5" rx="1"/><rect x="9" y="2.5" width="4.5" height="4.5" rx="1"/><rect x="2.5" y="9" width="4.5" height="4.5" rx="1"/><rect x="9" y="9" width="4.5" height="4.5" rx="1"/>',
  list: '<path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11"/>',
  device: '<rect x="1.5" y="4" width="13" height="7" rx="1.5"/><path d="M5.5 13.5h5"/>', chip: '<rect x="4" y="4" width="8" height="8" rx="1.5"/><path d="M6.5 1.8V4M9.5 1.8V4M6.5 12v2.2M9.5 12v2.2M1.8 6.5H4M1.8 9.5H4M12 6.5h2.2M12 9.5h2.2"/>',
  board: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><rect x="5" y="6" width="3.5" height="3.5" rx=".5"/><path d="M11 6v.1M11 8.5v.1M11 11v.1"/>', window: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="M2 6h12"/>',
  download: '<path d="M8 2.5v7.5M4.8 7 8 10.2 11.2 7M2.5 13.5h11"/>', archive: '<rect x="2" y="3" width="12" height="3.5" rx="1"/><path d="M3 6.5v5A1.5 1.5 0 0 0 4.5 13h7a1.5 1.5 0 0 0 1.5-1.5v-5M6.5 9h3"/>',
  link: '<path d="M6.5 9.5a2.8 2.8 0 0 0 4 0l2-2a2.8 2.8 0 0 0-4-4l-.7.7M9.5 6.5a2.8 2.8 0 0 0-4 0l-2 2a2.8 2.8 0 0 0 4 4l.7-.7"/>', folder: '<path d="M2 11.5v-7A1.5 1.5 0 0 1 3.5 3h2.8l1.5 2h4.7A1.5 1.5 0 0 1 14 6.5v5a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 2 11.5z"/>',
  bolt: '<path d="M9 1.8 3.5 9H8l-1 5.2L12.5 7H8z"/>', refresh: '<path d="M13 8a5 5 0 1 1-1.5-3.6M13 2.5v2.8h-2.8"/>', terminal: '<rect x="2" y="3" width="12" height="10" rx="1.5"/><path d="m4.8 6.3 2 1.7-2 1.7M8.5 10h2.7"/>',
  run: '<path d="M5 3.2v9.6L12.5 8z"/>', pause: '<path d="M5.5 3.5v9M10.5 3.5v9"/>', stop: '<rect x="4" y="4" width="8" height="8" rx="1"/>',
  cases: '<path d="m2.5 4.5 1.2 1.2L6 3.4M2.5 11l1.2 1.2L6 9.9M8.5 4.5h5M8.5 11h5"/>', compare: '<rect x="2" y="2.5" width="8" height="8" rx="1.5"/><rect x="6" y="5.5" width="8" height="8" rx="1.5"/>',
  outside: '<path d="M9.5 2.5h4v4M13.5 2.5 7.5 8.5M11.5 9.5v2.5a1.5 1.5 0 0 1-1.5 1.5H4A1.5 1.5 0 0 1 2.5 12V6A1.5 1.5 0 0 1 4 4.5h2.5"/>',
  person: '<circle cx="8" cy="5.3" r="2.6"/><path d="M3 13.5a5 5 0 0 1 10 0"/>',
  robot: '<rect x="3" y="5.5" width="10" height="7.5" rx="1.5"/><path d="M8 5.5V3M6 9v.1M10 9v.1M1.5 8.5v2M14.5 8.5v2"/>', gauge: '<path d="M2.8 12a6 6 0 1 1 10.4 0M8 9l2.5-3"/>',
  pointer: '<path d="m4 2.5 8.5 5.3-3.8.9-1.9 3.6z"/>', shield: '<path d="M8 2 3 4v3.7c0 3 2.1 5.2 5 6.3 2.9-1.1 5-3.3 5-6.3V4z"/>',
  schedule: '<rect x="2" y="3.5" width="12" height="10" rx="1.5"/><path d="M2 6.8h12M5.3 2v2.5M10.7 2v2.5"/>', settings: '<path d="M2 5h6M12 5h2M2 11h2M8 11h6"/><circle cx="10" cy="5" r="1.7"/><circle cx="6" cy="11" r="1.7"/>',
  kit: '<path d="M8 2 14 5.2 8 8.5 2 5.2zM2.5 8.2 8 11.2l5.5-3M2.5 11 8 14l5.5-3"/>', trash: '<path d="M2.5 4.5h11M6 4.5V3h4v1.5M4 4.5l.6 8.5h6.8l.6-8.5"/>', copy: '<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V4A1.5 1.5 0 0 0 9 2.5H4A1.5 1.5 0 0 0 2.5 4v5A1.5 1.5 0 0 0 4 10.5h1.5"/>', edit: '<path d="m3 13 .6-2.8L10.7 3l2.3 2.3-7.2 7.1z"/>',
};

export const Icon = ({ name }: { name: string }) =>
  <svg className="sign" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" dangerouslySetInnerHTML={{ __html: icons[name] ?? icons.question }} />;
