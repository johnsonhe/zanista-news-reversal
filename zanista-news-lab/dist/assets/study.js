'use strict';
let studyData,studyMode='major',studyPeriod='test';
const studyEl=id=>document.getElementById(id);
const studyMoney=x=>new Intl.NumberFormat('en-US',{style:'currency',currency:'USD',minimumFractionDigits:2,maximumFractionDigits:2}).format(x);
const studyPct=(x,d=3)=>x==null?'Undefined':`${x>=0?'+':''}${(100*x).toFixed(d)}%`;
const studyNum=(x,d=2)=>x==null?'Cash only':Number(x).toFixed(d);
const studyEscape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function studyTable(headers,rows,cls=''){return `<div class="table-scroll"><table class="${cls}"><thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;}
function studyCanvas(id){const c=studyEl(id),r=c.getBoundingClientRect(),d=window.devicePixelRatio||1;c.width=r.width*d;c.height=r.height*d;const ctx=c.getContext('2d');ctx.scale(d,d);ctx.font='12px system-ui';return {ctx,w:r.width,h:r.height};}
// Data may finish loading while the main workspace is still hidden.
// Redraw when its canvas acquires a visible size, including that first reveal.
function observeStudyCanvas(id,draw){const observer=new ResizeObserver(entries=>{if(entries.some(e=>e.contentRect.width>0&&e.contentRect.height>0))draw();});observer.observe(studyEl(id));}
function studyLine(ctx,values,x,y,color){ctx.strokeStyle=color;ctx.lineWidth=1.5;ctx.beginPath();values.forEach((v,i)=>i?ctx.lineTo(x(i),y(v)):ctx.moveTo(x(i),y(v)));ctx.stroke();}
function drawStudyEquity(){if(!studyData)return;const result=studyData.primary[studyMode][studyPeriod],{ctx,w,h}=studyCanvas('study-equity');if(!w)return;const gross=[];let v=10000;const row=studyData.experiments.find(r=>r.selected&&r.attention===(studyMode==='corroborated'));const own=result.equity;const grossEnd=row.periods[studyPeriod].gross.endingValue;
 // Exact gross series uses the stored gross daily returns, if available.
 const raw=result.grossReturns; if(raw){for(const x of raw){v*=1+x;gross.push(v);}}
 const lines=[{v:own,c:'#8de4b9'}];if(studyEl('study-show-spy').checked)lines.push({v:result.spy.equity,c:'#e5b66f'});if(gross.length)lines.push({v:gross,c:'#839ee9'});
 const values=lines.flatMap(x=>x.v),lo=Math.min(10000,...values)*.999,hi=Math.max(10000,...values)*1.001;const pad={l:53,r:15,t:15,b:27},x=i=>pad.l+i/(own.length-1)*(w-pad.l-pad.r),y=n=>pad.t+(hi-n)/(hi-lo)*(h-pad.t-pad.b);
 ctx.fillStyle='#829baa';ctx.strokeStyle='#293b49';ctx.lineWidth=.6;
 for(let i=0;i<4;i++){const value=lo+(hi-lo)*i/3,yy=y(value);ctx.beginPath();ctx.moveTo(pad.l,yy);ctx.lineTo(w-pad.r,yy);ctx.stroke();ctx.fillText('$'+value.toFixed(0),5,yy+3);}
 for(const line of lines)studyLine(ctx,line.v,x,y,line.c);
 const period=studyData.periods[studyPeriod];ctx.fillStyle='#829baa';ctx.fillText(period.start,pad.l,h-7);ctx.textAlign='right';ctx.fillText(period.end,w-pad.r,h-7);ctx.textAlign='left';
}
function drawEventAge(){if(!studyData)return;const {ctx,w,h}=studyCanvas('event-age-chart'),rows=studyData.eventAge.filter(r=>r.n&&r.meanReturn!=null);if(!rows.length){ctx.fillStyle='#9cb3c1';ctx.fillText('No complete event horizons in this sample.',15,40);return;}
 const p={l:40,r:55,t:18,b:30},cw=w-p.l-p.r,ch=h-p.t-p.b;let maxAtt=Math.max(1,...rows.map(r=>r.meanAttention))*1.25;let min=Math.min(0,...rows.map(r=>r.meanExcess)),max=Math.max(.001,...rows.map(r=>r.meanExcess));const spread=max-min;min-=spread*.15;max+=spread*.15;
 const x=i=>p.l+(i+.5)/rows.length*cw,yr=v=>p.t+(max-v)/(max-min)*ch,ya=v=>p.t+ch-v/maxAtt*ch;
 ctx.fillStyle='#365344';rows.forEach((r,i)=>ctx.fillRect(x(i)-Math.min(16,cw/rows.length*.25),ya(r.meanAttention),Math.min(32,cw/rows.length*.5),p.t+ch-ya(r.meanAttention)));
 studyLine(ctx,rows.map(r=>r.meanExcess),x,yr,'#e5b66f');ctx.fillStyle='#92a9b8';
 rows.forEach((r,i)=>ctx.fillText(String(r.age),x(i)-3,h-12));ctx.fillText('Sessions after entry',p.l,h-1);
 ctx.fillStyle='#a4c6b2';ctx.fillText('Articles',5,12);ctx.fillStyle='#e5b66f';ctx.fillText('Excess %',w-54,12);
 for(let i=0;i<3;i++){const att=maxAtt*i/2,ret=min+(max-min)*i/2;ctx.fillStyle='#92a9b8';ctx.fillText(att.toFixed(0),8,ya(att)+3);ctx.fillStyle='#d8b881';ctx.fillText((ret*100).toFixed(1)+'%',w-48,yr(ret)+3);}
}
function renderStudy(){if(!studyData)return;const r=studyData.primary[studyMode][studyPeriod],m=r.metrics,g=r.grossMetrics,period=studyData.periods[studyPeriod];
 studyEl('study-selection').textContent=`${period.start}–${period.end} · ${period.sessions} execution intervals. Half-life: ${studyData.selectedHalfLife?studyData.selectedHalfLife+' days':'no carryover'}. ${studyData.selectionReason}`;
 const cards=[['NET PROFIT',studyMoney(m.profit),`${studyPct(m.totalReturn)} after costs`],['NET SHARPE',studyNum(m.sharpe),`SPY ${studyNum(r.spy.metrics.sharpe)} · 0% rate reference`],['TRADE EPISODES',m.tradeCount,`${m.activeIntervals} intervals with exposure`],['MAX DRAWDOWN',studyPct(m.maxDrawdown),`Gross return ${studyPct(g.totalReturn)}`]];
 studyEl('study-metrics').innerHTML=cards.map(([a,b,c])=>`<div><small>${a}</small><strong>${b}</strong><small>${c}</small></div>`).join('');
 const ci=r.uncertainty;const uncertainty=ci?`<p class="study-explanation"><b>95% conditional bootstrap interval:</b> Sharpe ${ci.sharpe95?ci.sharpe95.map(v=>studyNum(v)).join(' to '):'undefined'} (${ci.definedSharpeDraws}/${ci.draws} resamples defined); excess return versus SPY ${ci.excessReturn95.map(v=>studyPct(v)).join(' to ')}. ${studyEscape(ci.caveat)}</p>`:'';
 studyEl('study-risk').innerHTML=`<div class="study-risk-grid">${[['Average / max gross exposure',`${studyPct(m.averageGrossExposure)} / ${studyPct(m.maxGrossExposure)}`],['Annual volatility',studyPct(m.volatility)],['Market beta',studyNum(m.marketBeta,4)],['One-way turnover',`${studyNum(m.turnoverOneWay,3)} × account value`],['Long / short contribution',`${studyPct(m.longContribution)} / ${studyPct(m.shortContribution)}`],['SPY total return',studyPct(r.spy.metrics.totalReturn)]].map(([a,b])=>`<span>${a}<b>${b}</b></span>`).join('')}</div>${uncertainty}`;
 studyEl('study-costs').innerHTML=studyTable(['Cost component','Dollars deducted'],Object.entries(m.costs).map(([key,value])=>`<tr><td>${studyEscape({halfSpread:'Half-spread',slippage:'Slippage',commission:'Commission',borrow:'Stock borrow',financing:'Financing'}[key]||key)}</td><td>${studyMoney(value)}</td></tr>`));
 renderEssential();renderExperiments();drawStudyEquity();
}
function renderEssential(){const base=studyData.experiments.find(r=>r.selected&&!r.attention),h=studyData.selectedHalfLife;
 const filters=[['Sentiment only · primary',r=>r.selected&&!r.attention],['Sentiment + attention · primary',r=>r.selected&&r.attention],['Enter one trading day later',r=>r.halfLife===h&&!r.attention&&r.delay===1&&r.cost==='ordinary'&&!r.recaps],['Higher trading costs',r=>r.halfLife===h&&!r.attention&&!r.delay&&r.cost==='higher'&&!r.recaps],['Include generic price recaps · diagnostic',r=>r.halfLife===h&&!r.attention&&!r.delay&&r.cost==='ordinary'&&r.recaps]];
 const rows=filters.map(([label,predicate])=>{const r=studyData.experiments.find(predicate),x=r.periods[studyPeriod];return `<tr><td>${label}</td><td>${studyPct(x.gross.totalReturn)}</td><td>${studyPct(x.net.totalReturn)}</td><td>${studyNum(x.net.sharpe)}</td><td>${x.net.tradeCount}</td><td>${studyPct(x.excessReturn)}</td></tr>`;});
 for(const r of studyData.diagnostics.filter(r=>!r.attention)){const x=r.periods[studyPeriod];rows.push(`<tr><td>${studyEscape(r.label)}</td><td>${studyPct(x.gross.totalReturn)}</td><td>${studyPct(x.net.totalReturn)}</td><td>${studyNum(x.net.sharpe)}</td><td>${x.net.tradeCount}</td><td>${studyPct(x.excessReturn)}</td></tr>`);}
 studyEl('essential-comparisons').innerHTML=studyTable(['Experiment','Before costs','After costs','Net Sharpe','Episodes','Excess vs SPY'],rows);
}
function renderExperiments(){const half=studyEl('experiment-half').value,recaps=studyEl('experiment-recaps').value;
 const rows=studyData.experiments.filter(r=>(half==='all'||r.halfLife===Number(half))&&(recaps==='all'||String(r.recaps)===recaps)).map(r=>{const x=r.periods[studyPeriod];return `<tr class="${r.selected?'study-selected':''}"><td>${r.selected?'Primary · ':''}${r.halfLife?r.halfLife+' days':'No carry'}</td><td>${r.attention?'With attention':'Sentiment only'}</td><td>${r.delay?'One day later':'Immediate'}</td><td>${r.cost}</td><td>${r.recaps?'Included':'Excluded'}</td><td>${studyPct(x.net.totalReturn)}</td><td>${studyNum(x.net.sharpe)}</td><td>${x.net.tradeCount}</td></tr>`;});
 studyEl('experiments-table').innerHTML=studyTable(['Half-life','Signal','Entry','Costs','Recaps','Net return','Net Sharpe','Episodes'],rows);
}
async function loadStudy(){try{const response=await fetch('assets/professor.json?v=5');if(!response.ok)throw new Error('Study request failed');studyData=await response.json();
 studyEl('study-period').addEventListener('change',e=>{studyPeriod=e.target.value;renderStudy();});studyEl('study-model').addEventListener('change',e=>{studyMode=e.target.value;renderStudy();});
 studyEl('study-show-spy').addEventListener('change',drawStudyEquity);
 for(const id of ['experiment-half','experiment-recaps'])studyEl(id).addEventListener('change',renderExperiments);
 studyEl('requirements-table').innerHTML=studyTable(['Requirement','Status','What is implemented / what remains'],studyData.requirements.map(r=>`<tr><td>${studyEscape(r.requirement)}</td><td><span class="status-label ${r.status==='partial'||r.status==='data required'?'partial':''}">${studyEscape(r.status)}</span></td><td>${studyEscape(r.detail)}</td></tr>`),'requirements-table');
 studyEl('groups-table').innerHTML=studyTable(['Dimension','Group','Setups','Mean 5-session return','Mean excess vs SPY'],studyData.groups.map(r=>`<tr><td>${studyEscape(r.dimension)}</td><td>${studyEscape(r.group)}</td><td>${r.n}</td><td>${studyPct(r.meanFiveSessionReturn)}</td><td>${studyPct(r.meanFiveSessionExcess)}</td></tr>`));
 studyEl('event-age-table').innerHTML=studyTable(['Age, sessions','Complete setups','Cumulative stock return','Cumulative excess vs SPY','Average articles'],studyData.eventAge.map(r=>`<tr><td>${r.age}</td><td>${r.n}</td><td>${studyPct(r.meanReturn)}</td><td>${studyPct(r.meanExcess)}</td><td>${r.meanAttention==null?'No observations':studyNum(r.meanAttention,1)}</td></tr>`));
 studyEl('protocol-note').textContent=`Protocol frozen ${new Date(studyData.protocol.frozenAt).toLocaleString('en-US')}. SHA-256 ${studyData.protocol.hash}. ${studyData.protocol.specification.testStatus} Predeclared forward window begins ${studyData.protocol.specification.prospectiveTestStart}; post-freeze data have not been loaded, so no forward performance is claimed. Raw licensed daily D/S and supporting story IDs stay in the local audit.`;
 renderStudy();drawEventAge();observeStudyCanvas('study-equity',drawStudyEquity);observeStudyCanvas('event-age-chart',drawEventAge);
 window.__professorStudy={getData:()=>studyData,getState:()=>({period:studyPeriod,mode:studyMode})};
 }catch(error){studyEl('study-selection').textContent='The computed study could not be loaded. Reload to try again.';console.error(error);}}
loadStudy();
