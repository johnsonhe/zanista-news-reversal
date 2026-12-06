'use strict';
const $=id=>document.getElementById(id);
const state={ticker:'AAPL',mode:'major',style:'line',range:'all',tab:'trades',event:0,start:0,end:0,hover:-1,drag:null};
let data,priceGeometry=null;
const colors={grid:'#26333f',text:'#7993a5',price:'#9ae5c0',blue:'#839ee9',amber:'#e5b66f',red:'#ed9c98'};
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=(n,d=2)=>n==null?'No trades':new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',maximumFractionDigits:d,minimumFractionDigits:d}).format(n);
const percent=(n,d=1)=>n==null?'No trades':`${n>=0?'+':''}${(n*100).toFixed(d)}%`;
const shortDate=d=>new Date(d+'T12:00:00Z').toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'});
const cls=n=>n>=0?'positive':'negative';
const stockIcon=t=>({AAPL:'a',MSFT:'m',NVDA:'n',AMD:'↗',TSLA:'T',BA:'B'})[t] ?? t[0];
const stock=()=>data.stocks[state.ticker];
const useExpandedSharpe = () => data.meta.expandedSharpe && $('tuned-period').value === 'expanded';
const sim=()=>stock().strategies[state.mode === 'corroborated' && useExpandedSharpe() ? 'expandedSharpe' : state.mode];
const events=()=>sim().events.slice().reverse();
const safeURL=s=>{try{const u=new URL(s);return /^https?:$/.test(u.protocol)?u.href:'#';}catch{return '#';}};

function activeButtons(id,attr,value){document.querySelectorAll(`#${id} button`).forEach(b=>{const active=b.dataset[attr]===String(value);b.classList.toggle('active',active);b.setAttribute('aria-pressed',active);});}
function setRange(range){state.range=range;const rows=stock().prices;state.end=rows.length-1;state.start=0;if(range!=='all'){const target=new Date(rows.at(-1).date+'T12:00:00Z');target.setDate(target.getDate()-Number(range));state.start=Math.max(0,rows.findIndex(r=>new Date(r.date+'T12:00:00Z')>=target));}activeButtons('ranges','range',range);drawPrice();}
function setTicker(ticker){state.ticker=ticker;state.event=0;state.hover=-1;state.range='all';state.start=0;state.end=stock().prices.length-1;render();document.querySelector('.stock-heading').scrollIntoView({behavior:'auto',block:'start'});$('live-status').textContent=`Selected ${ticker}. Charts and strategy results updated.`;}
function render(){
 const s=stock(),m=sim().metrics;
 $('watchlist-size').textContent=Object.keys(data.stocks).length;
 $('watchlist').innerHTML=Object.entries(data.stocks).map(([t,r])=>`<button class="watch-stock ${t===state.ticker?'active':''}" data-ticker="${t}" aria-pressed="${t===state.ticker}"><span class="watch-icon">${stockIcon(t)}</span><span><b>${t}</b><small>${esc(r.name)}</small></span><span class="watch-change ${cls(r.lastChange)}">${percent(r.lastChange)}</span></button>`).join('');
 $('ticker-icon').textContent=stockIcon(state.ticker);
 $('ticker-title').textContent=state.ticker;$('company-name').textContent=s.name;$('sector').textContent=s.sector;
 $('quote-date').textContent=shortDate(data.meta.end)+' snapshot · USD';$('last-price').textContent=money(s.lastPrice,2);$('last-change').textContent=percent(s.lastChange,2);$('last-change').className=cls(s.lastChange);
 $('price-legend').textContent=state.ticker;$('hold-legend').textContent=state.ticker;
 activeButtons('strategy-modes','mode',state.mode);activeButtons('chart-style','style',state.style);activeButtons('ranges','range',state.range);
 $('mode-description').textContent = state.mode === 'major'
   ? 'Profit candidate · negative average across fresh major news · 50% of available cash · 15% profit target.'
   : useExpandedSharpe()
     ? 'Five-year Sharpe leader · ' + tuneRuleLabel(data.meta.expandedSharpe)
     : 'Original Sharpe candidate · at least one strongly negative major story · 50% of available cash · 5% profit target.';
 const metrics=[
  ['STRATEGY PROFIT',money(m.profit,2),`${percent(m.totalReturn,3)} total return · $10,000 start`,cls(m.profit)],
  ['SHARPE RATIO',m.sharpe==null?'Cash only':m.sharpe.toFixed(2),m.tradeCount?`SPY <b>${s.spy.metrics.sharpe.toFixed(2)}</b> · zero-rate reference`:'No trades; zero return variability. Sharpe is undefined.',''],
  ['EXECUTED BUYS',m.tradeCount,m.tradeCount?`${m.exits} sold · ${m.openPositions} still open`:'Fully evaluated · no qualifying major-news trades',''],
  ['WORST DRAWDOWN',(m.maxDrawdown*100).toFixed(3)+'%',`SPY <b>${(s.spy.metrics.maxDrawdown*100).toFixed(1)}%</b> from its previous peak`,m.maxDrawdown<0?'negative':'']
 ];
 $('metrics').innerHTML=metrics.map(([label,value,sub,color])=>`<article class="metric-card"><div class="metric-label">${label}<span>✓</span></div><div class="metric-value ${color}">${value}</div><div class="metric-sub">${sub}</div></article>`).join('');
 $('risk-summary').textContent=`Full-period annual volatility: strategy ${(m.volatility*100).toFixed(2)}% · SPY ${(s.spy.metrics.volatility*100).toFixed(2)}%. SPY total return ${percent(s.spy.metrics.totalReturn,2)} over the same dates.`;
 const run = sim();
 $('trade-count').textContent = m.tradeCount;
 $('news-count').textContent = run.events.length;
 $('evaluation-status').textContent = `Evaluated ${data.meta.dates.length.toLocaleString()} sessions · ${run.priceSetups} passed the price screen · ${run.events.length} also passed the news screen · ${m.tradeCount} buys`;
 $('coverage-tag').textContent = `RavenPack · ${run.events.length} qualifying setups`;
 $('coverage-notes').innerHTML = `<p><b>${esc(state.ticker)} coverage</b> · ${run.scoredNewsWindows.toLocaleString()} sessions had fresh material news with a usable sentiment score. ${run.priceSetups} sessions met the price rule, and ${run.events.length} met both filters. The event labels summarize the type of news.</p>`;
 renderEvent();renderRecords();renderAnnual();drawPrice();drawEquity();
 $('equity-footer').innerHTML=`<span>Strategy <b>${money(m.endingValue)}</b></span><span>${state.ticker} buy &amp; hold <b>${money(s.stock.metrics.endingValue)}</b></span><span>SPY buy &amp; hold <b>${money(s.spy.metrics.endingValue)}</b></span>`;
}

function renderEvent(custom){
 const list=events();state.event=Math.min(state.event,Math.max(0,list.length-1));const ev=custom||list[state.event];$('event-count').textContent=`${list.length} major events`;
 if(!ev){$('event-detail').innerHTML='<div class="empty-event">No session met both the selected candidate’s price and news rules. See the coverage counts above.</div>';$('event-position').textContent='0 qualifying major events';$('previous-event').disabled=true;$('next-event').disabled=true;return;}
 const t=sim().trades.find(t=>t.signalDate===ev.date),article=t?.news||ev.news[0];
 const related=t?.supportingNews||ev.news;
 let explanation;
 if(t) explanation = `<b>Buy: ${shortDate(t.entryDate)}</b><br>${t.exitDate ? 'Sell: ' + shortDate(t.exitDate) : 'Open at period end'} · ${percent(t.return,2)} net return on cash used.`;
 else explanation = 'The setup qualified, but the stock was already held or the account lacked cash.';
 $('event-detail').innerHTML=`<div class="event-body"><div class="event-date">${shortDate(ev.date).toUpperCase()}</div><div class="event-move ${cls(ev.return)}">${percent(ev.return,2)}</div><div class="event-move-caption">prior-session move · relative-return Z ${ev.z.toFixed(2)}</div><span class="event-tag">MATERIAL NEWS · ${esc(article.majorCategory)}</span><h4>${esc(article.title)}</h4><div class="event-source">Our strategy annotation · RavenPack-based screen<br>Event labels are summaries.</div><div class="event-rule"><b>Why it is included</b><br>Company relevance ≥90, event relevance ≥70, similarity days ≥1. The price move and fresh material news passed the selected candidate’s entry rules. Routine previews, analyst commentary and generic price recaps do not qualify.<br><br>${explanation}<br><br>News is received between consecutive trading-day 9 a.m. New York cutoffs, including weekends. Entry is after the displayed decision cutoff, at 9:30 a.m. Overnight news is allowed; causality is not claimed.</div></div>`;
 $('event-position').textContent=custom?'Selected trade event':`${state.event+1} of ${list.length} major moves`;
 $('previous-event').disabled=state.event>=list.length-1;$('next-event').disabled=state.event<=0;
}

function renderRecords(){
 const s=stock(),trades=sim().trades;
 document.querySelectorAll('.tabs button').forEach(b=>{const active=b.dataset.tab===state.tab;b.classList.toggle('active',active);b.setAttribute('aria-selected',active);});
 if(state.tab==='news'){
  $('records-content').innerHTML=events().length?`<div class="table-scroll">${events().map(e=>e.news[0]).map(n=>`<article class="news-item"><span>${shortDate(n.date)}</span><div><b>${esc(n.title)}</b><small>Our generic event label · Qualifying material news and unusual prior decline</small></div><span class="news-sentiment positive">MATERIAL EVENT</span></article>`).join('')}</div>`:'<div class="record-empty"><b>Screen complete</b>No session passed both entry filters.</div>';return;
 }
 if(!trades.length){$('records-content').innerHTML='<div class="record-empty"><b>Evaluated: 0 qualifying trades</b>All sessions were screened. No event met every rule in this lens, so the $10,000 account remains in cash with $0 profit and 0% drawdown. Sharpe is undefined because returns never varied.</div>';return;}
 $('records-content').innerHTML=`<div class="table-scroll"><table><thead><tr><th>Trade / event label</th><th>Buy</th><th>Sell / execution</th><th>Net profit %</th><th>Net P&amp;L</th><th>Exit</th></tr></thead><tbody>${trades.slice().reverse().map(t=>`<tr data-trade="${t.id}" tabindex="0" aria-label="Inspect trade ${t.id}, entry ${t.entryDate}, return ${percent(t.return,2)}"><td><span class="trade-pill">${t.id}</span>${state.ticker}<div class="trade-name" title="${esc(t.news.title)}">${esc(t.news.title)}</div><div class="trade-category">${esc(t.category)}</div></td><td>${shortDate(t.entryDate)}<div class="trade-name">${money(t.entryPrice,2)}</div></td><td>${t.exitDate ? shortDate(t.exitDate) : "Open at period end"}<div class="trade-name">${money(t.exitPrice ?? t.markPrice,2)} · ${t.exitDate ? "open" : "final close mark"}</div></td><td class="${cls(t.return)}">${percent(t.return,3)}</td><td class="${cls(t.profit)}">${money(t.profit,2)}</td><td>${esc(t.exitReason)}</td></tr>`).join('')}</tbody></table></div>`;
}


function renderAnnual(){
 const rows=sim().annual;
 $('annual-content').innerHTML=`<div class="table-scroll"><table><thead><tr><th>Year</th><th>Strategy return</th><th>SPY return</th><th>Excess vs SPY</th><th>Strategy Sharpe</th><th>SPY Sharpe</th><th>Strategy volatility</th><th>SPY volatility</th><th>Strategy drawdown</th><th>SPY drawdown</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${r.year}${r.partial?' (partial)':''}</td><td class="${cls(r.strategy.totalReturn)}">${percent(r.strategy.totalReturn,2)}</td><td>${percent(r.spy.totalReturn,2)}</td><td class="${cls(r.excessReturn)}">${percent(r.excessReturn,2)}</td><td>${r.strategy.sharpe==null?'Cash only':r.strategy.sharpe.toFixed(2)}</td><td>${r.spy.sharpe==null?'Undefined':r.spy.sharpe.toFixed(2)}</td><td>${(r.strategy.volatility*100).toFixed(2)}%</td><td>${(r.spy.volatility*100).toFixed(2)}%</td><td>${percent(r.strategy.maxDrawdown,2)}</td><td>${percent(r.spy.maxDrawdown,2)}</td></tr>`).join('')}</tbody></table></div>`;
}

function setupCanvas(id){const canvas=$(id),rect=canvas.getBoundingClientRect(),dpr=window.devicePixelRatio||1;canvas.width=rect.width*dpr;canvas.height=rect.height*dpr;const ctx=canvas.getContext('2d');ctx.scale(dpr,dpr);ctx.clearRect(0,0,rect.width,rect.height);ctx.font='12px "DM Sans", system-ui';return {canvas,ctx,w:rect.width,h:rect.height};}
function text(ctx,label,x,y,align='left',color=colors.text){ctx.fillStyle=color;ctx.textAlign=align;ctx.fillText(label,x,y);}
function path(ctx,rows,xf,yf,color,width=1.5){ctx.beginPath();rows.forEach((r,i)=>i?ctx.lineTo(xf(r,i),yf(r,i)):ctx.moveTo(xf(r,i),yf(r,i)));ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();}
function triangle(ctx,x,y,up,color,label){ctx.beginPath();ctx.moveTo(x,y+(up?-6:6));ctx.lineTo(x-5,y+(up?4:-4));ctx.lineTo(x+5,y+(up?4:-4));ctx.closePath();ctx.fillStyle=color;ctx.fill();if(label){ctx.font='8px "DM Sans", system-ui';text(ctx,label,x,y+(up?16:-12),'center',color);ctx.font='12px "DM Sans", system-ui';}}

function drawPrice(){if(!data)return;const {ctx,w,h}=setupCanvas('price-chart');if(!w)return;const all=stock().prices,a=Math.max(0,Math.round(state.start)),b=Math.min(all.length-1,Math.round(state.end)),rows=all.slice(a,b+1);if(rows.length<2)return;
 const pad={l:18,r:57,t:20,b:31},cw=w-pad.l-pad.r,ch=h-pad.t-pad.b;let lo=Math.min(...rows.map(r=>r.low)),hi=Math.max(...rows.map(r=>r.high));const span=hi-lo;lo-=span*.1;hi+=span*.12;
 const x=i=>pad.l+i/(rows.length-1)*cw,y=v=>pad.t+(hi-v)/(hi-lo)*ch;
 for(let i=0;i<5;i++){const v=lo+(hi-lo)*i/4,yy=y(v);ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(w-pad.r,yy);ctx.strokeStyle=colors.grid;ctx.lineWidth=.6;ctx.stroke();text(ctx,'$'+v.toFixed(hi>100?0:1),w-10,yy+3,'right');}
 const count=w<500?4:6;for(let i=0;i<count;i++){const ind=Math.round(i/(count-1)*(rows.length-1)),d=new Date(rows[ind].date+'T12:00:00Z');const label=d.toLocaleDateString('en-US',{month:'short',year:'2-digit'});text(ctx,label,x(ind),h-9,i===0?'left':i===count-1?'right':'center');}
 ctx.save();ctx.beginPath();ctx.rect(pad.l,pad.t,cw,ch);ctx.clip();
 if(state.style==='candle'&&rows.length<280){const barw=Math.max(1,Math.min(7,cw/rows.length*.65));rows.forEach((r,i)=>{const color=r.close>=r.open?colors.price:colors.red;ctx.strokeStyle=color;ctx.beginPath();ctx.moveTo(x(i),y(r.high));ctx.lineTo(x(i),y(r.low));ctx.stroke();ctx.fillStyle=color;ctx.fillRect(x(i)-barw/2,Math.min(y(r.open),y(r.close)),barw,Math.max(1,Math.abs(y(r.open)-y(r.close))));});}
 else{const gradient=ctx.createLinearGradient(0,pad.t,0,h-pad.b);gradient.addColorStop(0,'#8de4b91c');gradient.addColorStop(1,'#8de4b900');ctx.beginPath();rows.forEach((r,i)=>i?ctx.lineTo(x(i),y(r.close)):ctx.moveTo(x(i),y(r.close)));ctx.lineTo(x(rows.length-1),h-pad.b);ctx.lineTo(x(0),h-pad.b);ctx.closePath();ctx.fillStyle=gradient;ctx.fill();path(ctx,rows,(_,i)=>x(i),r=>y(r.close),colors.price,1.5);}
 ctx.restore();const dateIndex=new Map(rows.map((r,i)=>[r.date,i])),hit=[];
 for(const ev of events()){if(!dateIndex.has(ev.date))continue;const i=dateIndex.get(ev.date),xx=x(i),yy=y(rows[i].close);ctx.save();ctx.translate(xx,yy-13);ctx.rotate(Math.PI/4);ctx.fillStyle=colors.amber;ctx.fillRect(-3,-3,6,6);ctx.restore();hit.push({x:xx,y:yy-13,type:'news',event:ev,index:a+i});}
 for(const t of sim().trades){for(const [date,up,type] of [[t.entryDate,true,'buy'],[t.exitDate,false,'sell']]){if(!dateIndex.has(date))continue;const i=dateIndex.get(date),xx=x(i),yy=y(up?rows[i].open:(t.exitAt==='close'?rows[i].close:rows[i].open))+(up?19:-26);triangle(ctx,xx,yy,up,up?colors.price:colors.red,rows.length<220?(up?'B':'S'):'');hit.push({x:xx,y:yy,type,trade:t,index:a+i});}}
 if(state.hover>=a&&state.hover<=b){const i=state.hover-a,xx=x(i),yy=y(rows[i].close);ctx.setLineDash([3,4]);ctx.strokeStyle='#608074';ctx.beginPath();ctx.moveTo(xx,pad.t);ctx.lineTo(xx,h-pad.b);ctx.stroke();ctx.setLineDash([]);ctx.beginPath();ctx.arc(xx,yy,3,0,Math.PI*2);ctx.fillStyle=colors.price;ctx.fill();}
 priceGeometry={a,b,x,y,pad,cw,ch,w,h,hit,rows};$('chart-range').textContent=`${shortDate(rows[0].date)} — ${shortDate(rows.at(-1).date)}`;
}
function drawEquity(){if(!data)return;const {ctx,w,h}=setupCanvas('equity-chart');if(!w)return;const s=stock(),series=[{name:'Stock',v:s.stock.equity,c:colors.blue},{name:'SPY',v:s.spy.equity,c:colors.amber}];series.push({name:'Strategy',v:sim().equity,c:colors.price});const pad={l:53,r:20,t:14,b:27},cw=w-pad.l-pad.r,ch=h-pad.t-pad.b,values=series.flatMap(s=>s.v);let lo=Math.min(10000,...values)*.96,hi=Math.max(...values)*1.04;
 const x=i=>pad.l+i/(data.meta.dates.length-1)*cw,y=v=>pad.t+(hi-v)/(hi-lo)*ch;
 for(let i=0;i<4;i++){const v=lo+(hi-lo)*i/3,yy=y(v);ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(w-pad.r,yy);ctx.strokeStyle=colors.grid;ctx.lineWidth=.6;ctx.stroke();text(ctx,'$'+(v/1000).toFixed(0)+'k',pad.l-11,yy+3,'right');}
 for(let i=0;i<4;i++){const n=Math.round((data.meta.dates.length-1)*i/3);text(ctx,new Date(data.meta.dates[n]+'T12:00:00Z').toLocaleDateString('en-US',{month:'short',year:'numeric'}),x(n),h-8,i===0?'left':i===3?'right':'center');}
 for(const seriesData of series)path(ctx,seriesData.v,(_,i)=>x(i),v=>y(v),seriesData.c,seriesData.name==='Strategy'?1.8:1.2);
}

function pointer(e){const g=priceGeometry;if(!g)return;const r=$('price-chart').getBoundingClientRect(),xx=e.clientX-r.left,yy=e.clientY-r.top,ind=Math.max(g.a,Math.min(g.b,Math.round((xx-g.pad.l)/g.cw*(g.b-g.a)+g.a)));
 const hit=g.hit.find(h=>Math.abs(h.x-xx)<9&&Math.abs(h.y-yy)<13);return {xx,yy,ind,hit};}
function showTooltip(p){const r=stock().prices[p.ind],tip=$('chart-tooltip');let extra='';if(p.hit?.type==='news')extra=p.hit.event.news[0].title;if(p.hit?.trade)extra=`${p.hit.type==='buy'?'BUY':'SELL'} · ${p.hit.trade.news.title}`;tip.innerHTML=`<strong>${shortDate(r.date)} · ${money(r.close,2)}</strong><span>${percent(r.dailyReturn,2)} daily · Z ${r.shockZ==null?'—':r.shockZ.toFixed(2)}</span>${extra?`<div style="margin-top:7px;color:#d8e0df">${esc(extra)}</div>`:''}`;tip.hidden=false;tip.style.left=Math.max(5,Math.min(priceGeometry.w-235,p.xx+12))+'px';tip.style.top=Math.max(5,Math.min(priceGeometry.h-100,p.yy-60))+'px';}
function selectEvent(ev){const list=events();state.event=Math.max(0,list.findIndex(e=>e.date===ev.date));renderEvent(ev);$('event-detail').closest('.event-panel').classList.add('focused');}
function inspectTrade(id){const t=sim().trades.find(t=>t.id===Number(id));if(!t)return;const rows=stock().prices,entry=rows.findIndex(r=>r.date===t.entryDate),exit=rows.findIndex(r=>r.date===t.exitDate);state.start=Math.max(0,entry-20);state.end=Math.min(rows.length-1,(exit<0?rows.length-1:exit+20));state.range='custom';activeButtons('ranges','range','custom');const ev=events().find(e=>e.date===t.signalDate);if(ev)selectEvent(ev);drawPrice();$('price-wrap').scrollIntoView({behavior:'auto',block:'center'});}

function bind(){
 $('watchlist').addEventListener('click',e=>{const b=e.target.closest('[data-ticker]');if(b)setTicker(b.dataset.ticker);});
 $('strategy-modes').addEventListener('click',e=>{const b=e.target.closest('[data-mode]');if(!b)return;const control = $('tuned-objective');
 control.value = b.dataset.mode === 'major' ? 'profit' : 'sharpe';
 control.dispatchEvent(new Event('change'));
 $('live-status').textContent=`Strategy changed to ${b.textContent}.`;});
 $('tuned-objective').addEventListener('change', e => {
   state.mode = e.target.value === 'profit' ? 'major' : 'corroborated';
   state.event = 0;
   render();
 });
 $('tuned-period').addEventListener('change', () => { state.event = 0; render(); });
 $('ranges').addEventListener('click',e=>{const b=e.target.closest('[data-range]');if(b)setRange(b.dataset.range);});
 $('chart-style').addEventListener('click',e=>{const b=e.target.closest('[data-style]');if(b){state.style=b.dataset.style;activeButtons('chart-style','style',state.style);if(state.style==='candle'&&state.end-state.start>=280)setRange('180');else drawPrice();}});
 $('reset-chart').addEventListener('click',()=>setRange('all'));
 $('previous-event').addEventListener('click',()=>{state.event=Math.min(events().length-1,state.event+1);renderEvent();});
 $('next-event').addEventListener('click',()=>{state.event=Math.max(0,state.event-1);renderEvent();});
 document.querySelector('.tabs').addEventListener('click',e=>{const b=e.target.closest('[data-tab]');if(b){state.tab=b.dataset.tab;renderRecords();}});
 $('records-content').addEventListener('click',e=>{const row=e.target.closest('[data-trade]');if(row)inspectTrade(row.dataset.trade);});
 $('records-content').addEventListener('keydown',e=>{const row=e.target.closest('[data-trade]');if(row&&(e.key==='Enter'||e.key===' ')){e.preventDefault();inspectTrade(row.dataset.trade);}});
 const canvas=$('price-chart');
 canvas.addEventListener('pointermove',e=>{if(!priceGeometry)return;const p=pointer(e);if(state.drag){const g=priceGeometry,delta=(e.clientX-state.drag.x)/g.cw*(state.drag.end-state.drag.start),width=state.drag.end-state.drag.start;state.start=Math.max(0,Math.min(stock().prices.length-1-width,state.drag.start-delta));state.end=state.start+width;drawPrice();return;}state.hover=p.ind;drawPrice();showTooltip(p);canvas.style.cursor=p.hit?'pointer':'crosshair';});
 canvas.addEventListener('pointerleave',()=>{if(!state.drag){state.hover=-1;$('chart-tooltip').hidden=true;drawPrice();}});
 canvas.addEventListener('pointerdown',e=>{if(e.pointerType==='touch')return;state.drag={x:e.clientX,start:state.start,end:state.end};canvas.setPointerCapture(e.pointerId);});
 canvas.addEventListener('pointerup',e=>{const drag=state.drag;state.drag=null;if(drag&&Math.abs(e.clientX-drag.x)>4){state.range='custom';activeButtons('ranges','range','custom');return;}const p=pointer(e);if(p?.hit?.event)selectEvent(p.hit.event);else if(p?.hit?.trade){const ev=events().find(v=>v.date===p.hit.trade.signalDate);if(ev)selectEvent(ev);}else if(p){const nearby=events().sort((a,b)=>Math.abs(Date.parse(a.date)-Date.parse(stock().prices[p.ind].date))-Math.abs(Date.parse(b.date)-Date.parse(stock().prices[p.ind].date)))[0];if(nearby&&Math.abs(Date.parse(nearby.date)-Date.parse(stock().prices[p.ind].date))<=3*86400000)selectEvent(nearby);}});
 canvas.addEventListener('wheel',e=>{if(!e.ctrlKey&&!e.metaKey)return;e.preventDefault();if(!priceGeometry)return;const p=pointer(e),all=stock().prices.length,old=state.end-state.start,newWidth=Math.max(30,Math.min(all-1,old*(e.deltaY>0?1.15:.85))),ratio=(p.ind-state.start)/old;state.start=Math.max(0,Math.min(all-1-newWidth,p.ind-ratio*newWidth));state.end=state.start+newWidth;state.range='custom';activeButtons('ranges','range','custom');drawPrice();},{passive:false});
 canvas.addEventListener('keydown',e=>{if(e.key==='Escape'){setRange('all');return;}if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();state.hover=Math.max(Math.round(state.start),Math.min(Math.round(state.end),(state.hover<0?Math.round(state.end):state.hover)+(e.key==='ArrowLeft'?-1:1)));drawPrice();const g=priceGeometry;showTooltip({ind:state.hover,xx:g.x(state.hover-g.a),yy:g.y(stock().prices[state.hover].close)});}});
 let frame;window.addEventListener('resize',()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{drawPrice();drawEquity();});});
}

async function main(){try{const response=await fetch('assets/ticker-sleeves.json?v=3');if(!response.ok)throw new Error(`Data request failed (${response.status})`);data=await response.json();state.mode=$('tuned-objective').value==='sharpe'?'corroborated':'major';$('date-badge').textContent=`${shortDate(data.meta.start)} — ${shortDate(data.meta.end)}`;$('loading').hidden=true;$('workspace').hidden=false;bind();state.end=stock().prices.length-1;render();if(document.fonts)document.fonts.ready.then(()=>{drawPrice();drawEquity();});window.__research={getState:()=>({...state}),getData:()=>data};}catch(error){$('loading').textContent='The research snapshot could not be loaded. Please reload the page.';console.error(error);}}
main();
