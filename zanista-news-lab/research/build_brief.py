"""Four pages: three paper reviews and one computed strategy-results page."""
from pathlib import Path
import html,json,shutil,os
os.environ.setdefault("MPLCONFIGDIR",str(Path(__file__).resolve().parent.parent/"tmp/matplotlib"))
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image,KeepTogether
from reportlab.lib.utils import ImageReader
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parent
DEST=ROOT.parent/'output/pdf';TMP=ROOT.parent/'tmp/pdfs';ASSETS=ROOT.parent/'dist/assets'
DEST.mkdir(parents=True,exist_ok=True);TMP.mkdir(parents=True,exist_ok=True)
PAPERS=json.loads((ROOT/'literature_review.json').read_text())
STUDY=json.loads((ASSETS/'professor.json').read_text())
NAVY=colors.HexColor('#163548');GREEN=colors.HexColor('#267b65');MUTED=colors.HexColor('#4d6573');LIGHT=colors.HexColor('#edf5f2')
styles=getSampleStyleSheet()
styles.add(ParagraphStyle(name='TitleCustom',fontName='Helvetica-Bold',fontSize=20,leading=24,textColor=NAVY,spaceAfter=9))
styles.add(ParagraphStyle(name='DeckCustom',fontName='Helvetica',fontSize=10,leading=14,textColor=MUTED,spaceAfter=10))
styles.add(ParagraphStyle(name='BodyCustom',fontName='Helvetica',fontSize=10.5,leading=14.6,spaceAfter=8,textColor=colors.HexColor('#233c4b')))
styles.add(ParagraphStyle(name='SectionCustom',fontName='Helvetica-Bold',fontSize=11.5,leading=15,textColor=GREEN,spaceBefore=6,spaceAfter=4))
styles.add(ParagraphStyle(name='SmallCustom',fontName='Helvetica',fontSize=8.5,leading=11,textColor=MUTED,spaceAfter=4))
styles.add(ParagraphStyle(name='TableCustom',fontName='Helvetica',fontSize=8.5,leading=11,textColor=NAVY))
styles.add(ParagraphStyle(name='TableHeadCustom',fontName='Helvetica-Bold',fontSize=8.5,leading=11,textColor=colors.white))

def clean(t):return t.replace('\u2013','-').replace('\u2014','-').replace('\u2011','-').replace('\u2019',"'").replace('\u00d7',' x ').replace('\u2265','>=').replace('\u2264','<=')
def para(t,style='BodyCustom'):return Paragraph(html.escape(clean(t)),styles[style])
def section(name,text):return [para(name,'SectionCustom'),para(text)]
def footer(c,doc):
 c.setStrokeColor(colors.HexColor('#cbdcd5'));c.line(42,37,570,37);c.setFont('Helvetica',8);c.setFillColor(MUTED)
 c.drawString(42,24,'ZANISTA | Research progress | November 23, 2026');c.drawRightString(570,24,f'{doc.page} / 4')

def callout(title,text):
 tab=Table([[Paragraph('<b>'+html.escape(title)+'</b><br/>'+html.escape(clean(text)),styles['BodyCustom'])]],colWidths=[528])
 tab.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('BOX',(0,0),(-1,-1),.5,colors.HexColor('#c9ded5')),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),3)]));return tab

flow=[]
for j,p in enumerate(PAPERS):
 flow += [para('LITERATURE REVIEW | '+p['year'],'DeckCustom'),para(p['title'],'TitleCustom'),para(p['authors']+' | '+p['venue'],'DeckCustom')]
 flow += section('Research question',p['question'])
 flow += section('Data and method',p['data']+' '+p['method'])
 flow += section('Main result',p['finding'])
 flow += [callout('In simple terms',p['plainMeaning']),Spacer(1,7)]
 flow += section('How we use this in Zanista',p['projectConnection'])
 flow += section('What this does not establish',p['limitation'])
 flow += [para(p['version'],'SmallCustom')]
 for src in p['sources']:
  flow.append(Paragraph('<link href="'+html.escape(src['url'],quote=True)+'" color="#267b65">'+html.escape(src['label'])+'</link>',styles['SmallCustom']))
 flow.append(PageBreak())

# All plotted values come from the same frozen study artifact as the website.
a=STUDY['primary']['major']['test'];b=STUDY['primary']['corroborated']['test'];sp=a['spy']
fig,axes=plt.subplots(1,2,figsize=(7.3,2.05),gridspec_kw={'width_ratios':[1.35,1]},layout='constrained')
for y,label,color in [(a['equity'],'Sentiment only','#287d65'),(b['equity'],'+ Attention','#4672aa'),(sp['equity'],'SPY buy & hold','#a96c18')]:axes[0].plot(y,label=label,color=color,linewidth=1.45)
axes[0].set(title='$10,000 over the 2026 holdout',xlabel='Execution intervals',ylabel='Account value, USD');axes[0].legend(fontsize=6.3,loc='upper left');axes[0].grid(alpha=.15)
vals=[a['metrics']['sharpe'],b['metrics']['sharpe'],sp['metrics']['sharpe']]
axes[1].bar(['Sentiment','+ Attention','SPY'],vals,color=['#287d65','#4672aa','#a96c18'],width=.58)
for i,v in enumerate(vals):axes[1].text(i,v+.025,f'{v:.2f}',ha='center',fontsize=8)
axes[1].set(title='Annualized net Sharpe',ylim=(0,max(vals)*1.25));axes[1].grid(axis='y',alpha=.15)
for ax in axes:
 ax.spines[['top','right']].set_visible(False);ax.tick_params(labelsize=7);ax.title.set_fontsize(9);ax.xaxis.label.set_size(8);ax.yaxis.label.set_size(8)
fig.savefig(TMP/'strategy-results.png',dpi=220);plt.close(fig)
flow += [para('STRATEGY RESULTS | THREE-YEAR RESEARCH WINDOW','DeckCustom'),para('Does attention improve news reversal?','TitleCustom')]
flow += [para('Six stocks: AAPL, MSFT, NVDA, AMD, TSLA, BA. Full history: Nov 1, 2023-Oct 30, 2026. Training: 2023-24; validation: 2025; retrospective holdout: Jan 2-Oct 30, 2026 (209 intervals).','DeckCustom')]
flow += [para('Rules and feasible entry','SectionCustom'),para('Receive news between consecutive 9am New York cutoffs, including weekends. Require company relevance >=90, event relevance >=70 and similarity days >=1. Average events within articles, then articles equally. Fresh negative material news plus a prior >=3% fall and stock-minus-SPY Z<=-2 starts long reversal exposure. Buy/rebalance at the opening price; measure open-to-open returns.')]
flow += [para('Sizing, selection and costs','SectionCustom'),para('Weight = 2% x the negative smoothed signal; attention multiplies by 1-3 using article counts versus the prior 60 sessions. Gross cap: 100%; cash earns 0%. Test half-lives 0, 1, 3, 5. Each produced only one validation episode, so the predeclared fallback is no carryover, not a proven optimum. Ordinary costs are 5bp per side; higher costs are 17bp, split into spread, slippage and commission.')]
rows=[[Paragraph(h,styles['TableHeadCustom']) for h in ['2026 experiment','Net profit','Net return','Net Sharpe','Episodes']]]
choices=[('Sentiment only',next(r for r in STUDY['experiments'] if r['selected'] and not r['attention'])),('Sentiment + attention',next(r for r in STUDY['experiments'] if r['selected'] and r['attention'])),('One-day-later entry',next(r for r in STUDY['experiments'] if r['halfLife']==0 and not r['attention'] and r['delay']==1 and r['cost']=='ordinary' and not r['recaps'])),('Higher-cost baseline',next(r for r in STUDY['experiments'] if r['halfLife']==0 and not r['attention'] and not r['delay'] and r['cost']=='higher' and not r['recaps'])),('Recaps included',next(r for r in STUDY['experiments'] if r['halfLife']==0 and not r['attention'] and not r['delay'] and r['cost']=='ordinary' and r['recaps']))]
for label,row in choices:
 m=row['periods']['test']['net'];rows.append([para(label,'TableCustom'),f'${m["profit"]:,.2f}',f'{m["totalReturn"]*100:+.3f}%',f'{m["sharpe"]:.2f}' if m['sharpe'] is not None else 'Undefined',str(m['tradeCount'])])
m=sp['metrics'];rows.append([para('SPY buy & hold','TableCustom'),f'${m["profit"]:,.2f}',f'{m["totalReturn"]*100:+.3f}%',f'{m["sharpe"]:.2f}','N/A'])
t=Table(rows,colWidths=[190,85,85,85,83],repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('FONTNAME',(1,1),(-1,-1),'Helvetica'),('FONTSIZE',(1,1),(-1,-1),9),('TEXTCOLOR',(0,1),(-1,-1),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
flow += [t,Spacer(1,7),Image(str(TMP/'strategy-results.png'),width=528,height=148)]
flow += [para('Interpretation and limits','SectionCustom'),para('Attention improves this small sample\'s Sharpe, but three episodes cannot establish an edge. Its 95% conditional block-bootstrap Sharpe interval is about -1.67 to 1.85. Both versions trail SPY in total return; average exposure is far below SPY\'s 100%. 2026 was previously inspected, so it is not untouched. Historical borrow availability is unknown and shorts are blocked. A separate historical 25-stock check ends Dec 2024; no later broad-universe result is claimed.','SmallCustom')]
flow += [para('Reproducibility: 64 fixed reversal configurations, local daily signal/story audit, frozen protocol and input hashes. Website: zanista-news-reversal-lab.acousticgenet3.chatgpt.site. All figures are simulated, after stated costs, with a zero-rate Sharpe reference. No post-freeze forward data are loaded.','SmallCustom')]
path=DEST/'zanista-research-brief.pdf'
SimpleDocTemplate(str(path),pagesize=(612,792),leftMargin=42,rightMargin=42,topMargin=38,bottomMargin=49,title='Zanista - Three papers and news reversal results',author='Zanista Research').build(flow,onFirstPage=footer,onLaterPages=footer)
pages=len(PdfReader(path).pages)
if pages!=4:raise ValueError(f'Brief must be exactly four pages; got {pages}')
shutil.copy2(path,ASSETS/'research-brief.pdf')
shutil.copy2(ROOT/'literature_review.json',ASSETS/'literature.json')
print(json.dumps({'pdf':str(path),'pages':pages}))
