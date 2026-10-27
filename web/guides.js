const chapters = [
  {id: 'inputs', label: 'Inputs & workflow', kicker: 'CHAPTER 01 · DEFINE AND READ AN EXPERIMENT'},
  {id: 'mathematics', label: 'Mathematics', kicker: 'CHAPTER 02 · UNDERSTAND THE FORMULATION'},
  {id: 'implementation', label: 'Code & implementation', kicker: 'CHAPTER 03 · FOLLOW THE SOURCE CODE'},
  {id: 'validation', label: 'Validation & evidence', kicker: 'CHAPTER 04 · CHECK THE EVIDENCE'},
  {id: 'experiments', label: 'Experiments and Results', kicker: 'CHAPTER 05 · CONNECT THEORY WITH MEASURED RESULTS'},
];
const $ = id => document.getElementById(id);
const clean = text => String(text).normalize('NFKD').replace(/\p{Diacritic}/gu, '').toLowerCase().replace(/\s+/g, ' ').trim();
const chapterId = location.pathname.split('/').filter(Boolean)[1] || 'inputs';
const current = chapters.find(c => c.id === chapterId) || chapters[0];
let records = [], observer;

function activeSection(id) {
  for (const record of records) {
    if (record.id === id) record.link.setAttribute('aria-current', 'location');
    else record.link.removeAttribute('aria-current');
  }
}

function updateActiveSection() {
  const visible = records.filter(record => !record.element.hidden);
  if (!visible.length) return activeSection(null);
  const next = visible.find(record => record.element.getBoundingClientRect().bottom > 110) || visible.at(-1);
  activeSection(next.id);
}

function observeSections() {
  observer?.disconnect();
  if ('IntersectionObserver' in window) {
    observer = new IntersectionObserver(updateActiveSection, {rootMargin: '-30px 0px -65% 0px', threshold: [0, .1, .5, 1]});
    records.filter(record => !record.element.hidden).forEach(record => observer.observe(record.element));
  }
  updateActiveSection();
}

function searchChapter() {
  const query = clean($('guide-search').value), words = query.split(' ').filter(Boolean);
  let matches = 0;
  for (const record of records) {
    const match = words.every(word => record.searchText.includes(word));
    record.element.hidden = !match;
    record.link.hidden = !match;
    if (match) matches++;
    for(const detail of record.element.querySelectorAll('.math-technical')){
      if(query&&match){
        if(detail.dataset.beforeSearch===undefined)detail.dataset.beforeSearch=String(detail.open);
        const main=record.element.cloneNode(true);main.querySelectorAll('.math-technical').forEach(node=>node.remove());
        if(!words.every(word=>clean(main.textContent).includes(word)))detail.open=true;
      }else if(detail.dataset.beforeSearch!==undefined){detail.open=detail.dataset.beforeSearch==='true';delete detail.dataset.beforeSearch}
    }
  }
  $('clear-search').hidden = !query;
  $('no-matches').hidden = matches > 0;
  $('no-matches-detail').textContent = `No section in this chapter contains all the words in “${$('guide-search').value.trim()}”. Try a field name such as “density”, a quantity such as “energy”, or clear the search.`;
  $('search-status').textContent = query ? `${matches} of ${records.length} sections match. Searches include the full section text.` : `${records.length} sections · Search the full text below.`;
  $('section-count').textContent = query ? `${matches}/${records.length}` : String(records.length);
  observeSections();
}

function clearSearch() {
  $('guide-search').value = '';
  searchChapter();
  $('guide-search').focus();
}

function prepareContent(section, title) {
  for (const table of section.querySelectorAll('table')) {
    const wrapper = document.createElement('div');
    wrapper.className = 'table-scroll';
    wrapper.tabIndex = 0;
    wrapper.setAttribute('role', 'region');
    wrapper.setAttribute('aria-label', `${title}: scrollable reference table`);
    table.before(wrapper);
    wrapper.append(table);
  }
  for (const equation of section.querySelectorAll('.equation')) {
    equation.tabIndex = 0;
    if (!equation.hasAttribute('aria-label') && !equation.hasAttribute('role')) {
      equation.setAttribute('role', 'region');
      equation.setAttribute('aria-label', equation.querySelector('math')?.getAttribute('aria-label') || 'Equation; scroll horizontally if needed');
    }
  }
  for (const link of section.querySelectorAll('a[href]')) {
    const url = new URL(link.getAttribute('href'), location.href);
    if (url.origin !== location.origin && ['http:', 'https:'].includes(url.protocol)) {
      link.rel = 'noopener noreferrer';
      link.target = '_blank';
    }
  }
}

function restoreAnchor() {
  let id;
  try { id = decodeURIComponent(location.hash.slice(1)); } catch { return; }
  const record = records.find(record => record.id === id);
  if (!record) return;
  if (record.element.hidden) {
    $('guide-search').value = '';
    searchChapter();
  }
  requestAnimationFrame(() => {
    record.element.scrollIntoView({block: 'start', behavior: 'instant'});
    activeSection(id);
  });
}

async function init() {
  document.querySelector(`[data-chapter="${current.id}"]`)?.setAttribute('aria-current', 'page');
  $('chapter-kicker').textContent = current.kicker;
  $('guide-search-form').addEventListener('submit', event => event.preventDefault());
  $('guide-search').addEventListener('input', searchChapter);
  $('guide-search').addEventListener('keydown', event => { if (event.key === 'Escape') clearSearch(); });
  $('clear-search').addEventListener('click', clearSearch);
  $('reset-search').addEventListener('click', clearSearch);
  try {
    const {default: guide} = await import(`/assets/guides/${current.id}.js`);
    document.title = `${guide.title} · TPMS handbook`;
    $('chapter-title').textContent = guide.title;
    $('chapter-description').textContent = guide.description;
    const fragment = document.createDocumentFragment(), contents = document.createDocumentFragment();
    records = guide.sections.map(item => {
      const section = document.createElement('section'), heading = document.createElement('h2'), link = document.createElement('a'), permalink = document.createElement('a');
      section.id = item.id;
      heading.id = `${item.id}-heading`;
      section.setAttribute('aria-labelledby', heading.id);
      heading.textContent = item.title;
      permalink.href = `#${item.id}`;
      permalink.className = 'section-permalink';
      permalink.textContent = '#';
      permalink.setAttribute('aria-label', `Link to ${item.title}`);
      heading.append(permalink);
      section.append(heading);
      const body = document.createElement('div');
      body.innerHTML = item.html;
      section.append(body);
      prepareContent(section, item.title);
      fragment.append(section);
      link.href = `#${item.id}`;
      link.textContent = item.title;
      link.addEventListener('click', () => activeSection(item.id));
      contents.append(link);
      return {id: item.id, element: section, link, searchText: clean(`${item.title} ${body.textContent}`)};
    });
    $('chapter').replaceChildren(fragment);
    $('chapter-contents').replaceChildren(contents);
    $('chapter').setAttribute('aria-busy', 'false');
    const words = records.reduce((count, record) => count + record.searchText.split(' ').length, 0);
    $('chapter-meta').textContent = `${records.length} sections · About ${Math.ceil(words/220)} minutes to read · Stored with the local application`;
    if(guide.readingMode==='walkthrough'){
      const mainWords=records.reduce((count,record)=>{const copy=record.element.cloneNode(true);copy.querySelectorAll('.math-technical').forEach(node=>node.remove());return count+clean(copy.textContent).split(' ').length},0);
      $('chapter-meta').textContent=`${records.length} steps · About ${Math.ceil(mainWords/220)} minutes for the walkthrough · Optional technical details · Stored with the local application`;
    }
    for (const chapter of chapters.filter(item => item.id !== current.id)) {
      const link = document.createElement('a'), label = document.createElement('small');
      link.href = `/guide/${chapter.id}`;
      label.textContent = 'Continue in the handbook';
      link.append(label, document.createTextNode(`${chapter.label} →`));
      $('chapter-pagination').append(link);
    }
    searchChapter();
    restoreAnchor();
    window.addEventListener('hashchange', restoreAnchor);
    let scheduled = false;
    window.addEventListener('scroll', () => {
      if (!scheduled) { scheduled = true; requestAnimationFrame(() => {updateActiveSection(); scheduled = false;}); }
    }, {passive:true});
  } catch (error) {
    $('chapter-description').textContent = 'This chapter could not be loaded from the local application.';
    $('chapter').replaceChildren();
    const message = document.createElement('p');
    message.className = 'loading-note';
    message.textContent = `Reload this page after checking the local service. Details: ${error.message}`;
    $('chapter').append(message);
    $('chapter').setAttribute('aria-busy', 'false');
    $('search-status').textContent = 'Chapter unavailable. Search will be available when the content loads.';
    $('guide-search').disabled = true;
    console.error('Handbook chapter failed to load:', error);
  }
}
init();
