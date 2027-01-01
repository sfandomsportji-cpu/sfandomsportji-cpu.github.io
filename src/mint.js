// Mobile enhancements use the generated article, schedule and discussion links.
(() => {
  const media = matchMedia('(max-width:760px),screen and (pointer:coarse) and (orientation:landscape) and (max-height:520px)');
  const root = document.querySelector('main[data-mint]');
  if (!root) return;
  const path = root.dataset.mint;
  const q = (s,p=root) => p.querySelector(s);
  const all = (s,p=root) => [...p.querySelectorAll(s)];
  function make(tag,cls,text) {
    const n = document.createElement(tag);
    n.className = cls; n.textContent = text || ''; return n;
  }
  function link(href, text, cls='') {
    const a=make('a',cls,text); a.href=href; return a;
  }
  const mobile = (name='div',cls='',text='')=>make(name,'mint-only '+cls,text);
  function hide(n){n?.classList.add('mint-hide')}
  const special='/src/mint-feature.htm';
  function feature(){
    const a=link(special,'','mint-only mint-special');
    const text=make('span','','안세영, 두 번의 16–13');
    text.prepend(make('small','','BADMINTON　 /　 SPECIAL 01'));
    a.append(text,make('span','','↗'));return a;
  }
  function filter(parent, labels, apply) {
    const strip=mobile('div','mint-filters');
    labels.forEach((name,i)=>{
      const b=make('button','',name);
      b.type='button';
      b.onclick=()=>{
        all('button',strip).forEach(t=>t.setAttribute('aria-pressed',String(t===b)));
        apply(i);
      };
      strip.append(b);
    });
    parent.prepend(strip);
    strip.firstChild.click();
  }
  function dock(){
    const nav=mobile('nav','mint-dock');
    nav.setAttribute('aria-label','모바일 바로가기');
    const actions=[
      ['/','홈','M2 11L12 2L22 11V22H15V14H9V22H2Z'],
      ['/games/','경기','M3 5H21V21H3ZM7 2V8M17 2V8M3 11H21M8 16H10'],
      ['/analysis/','분석','M4 20V12H8V20ZM10 20V4H14V20ZM16 20V9H20V20Z'],
      [special,'특집','M3 4Q8 2 12 5Q16 2 21 4V20Q17 18 12 21Q7 18 3 20Z M12 5V21'],
      ['/community/','팬 보드','M2 3H22V18H11L6 22V18H2ZM7 9H17M7 13H13']
    ];
    for(const [url,label,d] of actions){
      const a=link(url,label);
      if(path===url || url==='/analysis/' && path.startsWith(url))a.setAttribute('aria-current','page');
      a.insertAdjacentHTML('afterbegin','<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+d+'"/></svg>');
      nav.append(a);
    }
    document.body.append(nav);
  }
  function saved(){
    try{return JSON.parse(localStorage.getItem('sf-news-saved')||'[]').filter(x=>typeof x.title==='string' && /^\/news\//.test(x.url))}catch{return []}
  }
  function news(list){
    const savedBtn=q('#mint-saved');
    if(savedBtn){
      const shelf=mobile('div','mint-board mint-hide');
      savedBtn.after(shelf);
      savedBtn.onclick=()=>{
        shelf.classList.toggle('mint-hide');
        shelf.replaceChildren();
        const records=saved();
        for (const item of records)shelf.append(link(item.url,item.title,'mint-special'));
        if(!records.length)shelf.textContent='기사에서 ♡를 누르면 이 기기에 보관돼요.';
      };
    }
    if(!list)return;
    const cards=all('a.li',list);
    const msg=mobile('p','mint-board','이 종목의 뉴스는 준비 중이에요.');
    const label=mobile('h2','mint-title','TOP STORIES');
    list.before(label,msg);
    const groups=['전체','농구','야구','축구','배드민턴','배구'];
    const match=[/./,/농구|NBA|KBL/i,/야구|KBO|MLB|NPB/i,/축구|SOCCER|EPL|UEFA/i,/배드민턴|BWF/i,/배구|KOVO/i];
    if(path==='/news/'){msg.classList.add('mint-hide');cards[0]?.classList.add('mint-top');return}
    filter(list.parentElement,groups,i=>{
      let count=0;
      cards.forEach(a=>{
        const show=!i || match[i].test(a.textContent);
        a.classList.toggle('mint-hide',!show);
        a.classList.toggle('mint-feature',show&&!count&&!!q('img',a));
        if(show)count++;
      });
      msg.classList.toggle('mint-hide',!!count || !cards.length);
      label.textContent=i?groups[i]+' 뉴스':'TOP STORIES';
    });
  }
  function saveArticle(){
    const h=q('h1');if(!h)return;
    const b=mobile('button','mint-save');
    const update=()=>{const on=saved().some(x=>x.url===path);b.textContent=on?'♥ 보관됨':'♡ 보관';b.setAttribute('aria-pressed',String(on))};
    b.onclick=()=>{
      const records=saved(),next=records.filter(x=>x.url!==path);
      if(next.length===records.length)next.unshift({url:path,title:h.textContent.trim()});
      try{localStorage.setItem('sf-news-saved',JSON.stringify(next.slice(0,100)));update()}catch{b.textContent='이 기기에서는 저장할 수 없어요'}
    };
    h.after(b);update();
  }
  function hub(){
    const list=q('.main .list');
    const cards=list?all('a.li',list):[];
    const intro=q('.mint-intro');
    const head=q('.page-head');
    const names={'/nba/':'NBA','/mlb/':'MLB','/analysis/':'ANALYSIS','/community/':'FAN BOARD','/magazine/':'MAGAZINE','/sitemap/':'SITEMAP'};
    if(names[path]){
      const h=mobile('div','mint-title',names[path]+'.');
      if(path!=='/nba/'){
        if(intro)intro.prepend(h);
        else{h.style.margin='16px 3.5vw';root.prepend(h)}
      }
      if(path!=='/mlb/' && path!=='/nba/')hide(head);
    }
    if(path==='/'){
      q('.m-home .m-an')?.after(feature());
      const rate=q('.m-home [data-rate]');
      if(rate)rate.replaceChildren(link('/analysis/review/',rate.textContent+' ＋'));
      // 홈 매거진 카드: "MAGAZINE" 대신 몇 호인지 보여 준다 (VOL.04 · SOCCER)
      all('.m-mag a.li').forEach(a=>{
        const v=a.pathname.match(/vol0*(\d+)/i)?.[1],t=q('.tag',a);
        if(v&&t)t.textContent=t.textContent.replace('MAGAZINE','VOL.'+v.padStart(2,'0'));
      });
    }
    if(path==='/news/'||path==='/news/morning/'){hide(head);news(list)}
    else if(path.startsWith('/news/'))saveArticle();
    if(path==='/nba/') {
      const wrap=q('section#preseason')?.parentElement;
      if(wrap)wrap.style.removeProperty('padding-top');
    }
    if(path==='/analysis/'&&list){
      const tags=cards.map(a=>q('.tag',a)?.textContent.split('·').pop().trim()||'');
      const groups=['전체',...new Set(tags.filter(Boolean))];
      const picked=all('.mint-intro .m-an');
      const selected=new Set(picked.map(a=>a.href));
      filter(intro,['전체',...groups.slice(1)],i=>{
        picked.forEach(a=>a.classList.toggle('mint-hide',!!i));
        cards.forEach((a,j)=>a.classList.toggle('mint-hide',i?tags[j]!==groups[i]:selected.has(a.href)));
      });
      const rate=q('.mint-rate'),filters=q('.mint-filters');if(rate&&filters)rate.after(filters);
    }
    if(path==='/magazine/'&&cards.length){
      const vols=cards.map(a=>a.pathname.match(/vol0*(\d+)/i)?.[1]||'');
      const groups=['전체',...new Set(vols.filter(Boolean))];
      const ad=feature();
      filter(list,groups.map(s=>s.padStart(2,'0')),i=>{
        // 전체 보기는 첫 카드만 크게, 호(VOL)를 고르면 그 호의 커버 스토리를 모두 크게 보여 주고 특집 링크는 맨 끝에 둔다.
        let first=true,last=null;
        cards.forEach((a,j)=>{
          const show=!i||vols[j]===groups[i];
          a.classList.toggle('mint-hide',!show);
          a.classList.toggle('mint-feature',show&&!!q('img',a)&&(!!i||first));
          if(show){last=a;if(first&&!i)a.after(ad);first=false}
        });
        if(i&&last)last.after(ad);
      });
    }
    if(path==='/mlb/'){
      hide(head);
      const l=mobile('div','mint-links');
      l.style.marginInline='3.5vw';
      for(const [u,t] of [['#lcs','챔피언십'],['/special/postseason-2026/#division','디비전'],['/special/postseason-2026/','전체 대진표'],['/community/?ch=MLB','팬 보드']])l.append(link(u,t));
      q('.mint-title').after(l);
      for(const a of all('.matchup')){
        const rows=all('.row',a);if(rows.length!==2)continue;
        const box=mobile('div','mint-series');
        const scores=rows.map(row=>q('.ds-w',row)?.textContent);
        if(!scores.every(Boolean))continue;
        for (const row of rows){
          const team=make('span','',q('.ds-name',row)?.firstChild?.textContent);
          const logo=q('.tlogo-wrap',row);if(logo)team.prepend(logo.cloneNode(true));
          box.append(team);hide(row);
        }
        box.firstChild.after(make('b','',scores.join(' : ')));
        rows[0].before(box);
        if(a.closest('#worldseries')&&Math.max(...scores.map(Number))<4)hide(q('.when',a));
      }
    }
    if(path==='/community/'){
      const quick=q('.quick'),channels=q('[data-chips]')||q('.board-grid');
      if(quick)quick.id='mint-quick';
      if(channels)channels.id='mint-channels';
      const focus=new URLSearchParams(location.search);
      if(focus.has('thread')||focus.has('ch')||location.hash==='#write')hide(q('#mint-talk'));
      const creed=q('.fan-creed');
      if(creed){
        const note=mobile('details','mint-board');
        note.append(make('summary','',q('h2',creed).textContent),q('.fan-creed__en',creed).cloneNode(true));
        creed.after(note);hide(creed);
      }
    }
    if(path==='/sitemap/'){
      const wrap=q('.sm-grid');if(!wrap)return;
      const grid=mobile('div','mint-grid'),search=mobile('input','mint-search');
      search.type='search';search.placeholder='팀명 또는 기사 제목 검색';search.setAttribute('aria-label',search.placeholder);
      all('.site-header .nav a',document).forEach(a=>grid.append(link(a.href,a.textContent)));
      wrap.before(search,grid,feature());
      const items=all('.sm-grid a,.sm-group a');
      search.oninput=()=>items.forEach(a=>a.classList.toggle('mint-hide',!(a.textContent+' '+a.href).toLowerCase().includes(search.value.toLowerCase().trim())));
    }
    if(path.startsWith('/analysis/')){
      const bars=all('.pb-row').filter(row=>/최근 (20|50|100)경기 승률/.test(row.textContent));
      if(bars.length===3){
        const panel=mobile('div','mint-board');
        const values=make('div','mint-values');
        q('.prose').prepend(panel);panel.append(values);
        filter(panel,['20경기','50경기','100경기'],i=>{
          const row=bars.find(r=>r.textContent.includes(['20경기','50경기','100경기'][i]));
          if(row)values.replaceChildren(row.cloneNode(true));
        });
        all('button',panel)[2].click();
      }
    }
    dock();
    if(location.hash){const target=document.getElementById(location.hash.slice(1));if(target)requestAnimationFrame(()=>target.scrollIntoView())}
  }
  function start(){
    if(!media.matches)return;
    media.removeEventListener('change',start);
    hub();
  }
  media.addEventListener('change',start);
  start();
})();
