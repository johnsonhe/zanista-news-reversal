from pathlib import Path
import json, html
import pandas as pd
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle, Image, KeepTogether
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parent
OUT=ROOT.parent/'output/pdf/zanista_reversal_research_brief.pdf'
S=json.loads((ROOT/'results/summary.json').read_text())
A=pd.read_csv(ROOT/'results/annual_metrics.csv')
fontdir=Path('/private/tmp/zanista_plot_deps/matplotlib/mpl-data/fonts/ttf')
for name,file in [('DV','DejaVuSans.ttf'),('DV-Bold','DejaVuSans-Bold.ttf')]:pdfmetrics.registerFont(TTFont(name,str(fontdir/file)))
pdfmetrics.registerFontFamily('DV',normal='DV',bold='DV-Bold',italic='DV',boldItalic='DV-Bold')
NAVY=colors.HexColor('#153047'); TEAL=colors.HexColor('#087E8B'); GRAY=colors.HexColor('#526372')
sty={
 'tag':ParagraphStyle('tag',fontName='DV-Bold',fontSize=8.3,leading=11,textColor=TEAL,spaceAfter=10),
 'title':ParagraphStyle('title',fontName='DV-Bold',fontSize=20,leading=24,textColor=NAVY,spaceAfter=9),
 'meta':ParagraphStyle('meta',fontName='DV',fontSize=9,leading=12.5,textColor=GRAY,spaceAfter=13),
 'body':ParagraphStyle('body',fontName='DV',fontSize=10,leading=14,textColor=NAVY,spaceAfter=9),
 'small':ParagraphStyle('small',fontName='DV',fontSize=8.5,leading=11.5,textColor=GRAY,spaceAfter=7),
 'label':ParagraphStyle('label',fontName='DV-Bold',fontSize=9,leading=12,textColor=TEAL,spaceBefore=4,spaceAfter=4),
 'cell':ParagraphStyle('cell',fontName='DV',fontSize=8.5,leading=11,textColor=NAVY),
 'tiny':ParagraphStyle('tiny',fontName='DV',fontSize=7.5,leading=10,textColor=NAVY),
}
story=[]
def P(t,s='body'):return Paragraph(t,sty[s])
def add(t,s='body'):story.append(P(t,s))
def sec(h,t):story.append(KeepTogether([P(h,'label'),P(t)]))
def ref(t,url):add(t+' <link href="'+html.escape(url,quote=True)+'" color="#087E8B"><u>Open source</u></link>.','small')
def page(tag,title,meta):
 if story:story.append(PageBreak())
 add(tag,'tag');add(title,'title');add(meta,'meta')
def table(rows,widths,small=False):
 st='tiny' if small else 'cell'
 tab=Table([[P(str(v),st) for v in row] for row in rows],colWidths=widths,hAlign='LEFT')
 tab.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#EAF5F5')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),('TOPPADDING',(0,0),(-1,-1),4 if not small else 2.5),('BOTTOMPADDING',(0,0),(-1,-1),4 if not small else 2.5),('LINEBELOW',(0,0),(-1,0),.7,TEAL),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F5F8FA')])]))
 story.extend([tab,Spacer(1,10)])
def pct(x):return f'{x*100:.1f}%'
def num(x):return f'{x:.2f}'

page('PAPER 01 / UNDERSTANDING REVERSAL','Why do some price drops bounce back?','Da, Zhi; Liu, Qianqiu; Schaumburg, Ernst (2014). <i>A Closer Look at the Short-Term Return Reversal.</i> Management Science 60(3), 658-674.')
sec('THE QUESTION IN PLAIN LANGUAGE','A falling share price can reflect worse business prospects or temporary selling pressure. The paper asks whether separating those explanations makes a buy-the-dip strategy more effective.')
sec('WHAT THE AUTHORS ACTUALLY DID','They study U.S. stocks with analyst coverage from January 1982 to March 2009. Analyst earnings forecasts help estimate changes in expected future profits. They subtract estimated normal returns and profit-related news from each stock\'s return. The remaining move is the <b>residual</b>. Within each industry, they buy the tenth of stocks with the lowest prior-month residuals and short the highest tenth for one month.')
sec('WHAT THEY FOUND','The residual strategy earns <b>1.57% per month before trading costs</b>, compared with 0.67% for ordinary reversal. After adjustment for three common market risk factors, the estimated extra return, called <b>alpha</b>, is <b>1.34% versus 0.33% monthly</b>. The residual estimate is statistically stronger. These are historical long-short portfolio results; alpha is not the same as beating the S&amp;P 500 by that amount.')
sec('A SIMPLE EXAMPLE - ILLUSTRATIVE, NOT PAPER DATA','Imagine two retailers each fall 6%. Retailer A also cuts its expected profits sharply. Retailer B has no comparable change in its business outlook. A basic dip-buying rule treats them alike. A news-aware approach would ask whether B has more room to recover because its price moved further than its business information would justify. This is a hypothesis, not proof that B is cheap. An overlooked problem could still explain B\'s fall.')
sec('WHAT THIS MEANS FOR OUR PROJECT','The useful idea is to explain the drop before buying it. For Zanista.ai, that suggests comparing equally large drops with and without new business information. The fair test holds the trading rules fixed and changes only the news filter. A higher win rate alone is insufficient: a few large losses can erase many small rebounds. The test must also consider time spent out of the market, trading costs and the size of losses.')
add('<b>Limit:</b> the study ends in 2009, depends on analyst coverage, and does not validate our daily SPY rule. The new experiment needs its own evidence.','small')
ref('Paper: Sections 2-3 and Table 2. DOI: 10.1287/mnsc.2013.1766.','https://academicweb.nd.edu/~zda/Reversal.pdf')

page('PAPER 02 / OLD NEWS AND TEMPORARY REACTIONS','Can old news move a stock twice?','Tetlock, Paul C. (2011). <i>All the News That\'s Fit to Reprint: Do Investors React to Stale Information?</i> Review of Financial Studies 24(5), 1481-1512.')
sec('THE QUESTION IN PLAIN LANGUAGE','Investors may react when they notice a headline, even if its information was already public. The paper tests whether reactions to repeated information are more likely to reverse.')
sec('WHAT THE AUTHORS ACTUALLY DID','Tetlock uses Dow Jones news from November 1996 to October 2008. One main sample contains over 850,000 firm-news days covering 10,187 U.S. firms. He compares each story\'s wording with the previous ten stories about the same company. Greater overlap means more <b>staleness</b>, or repeated information. He then measures returns during the following week and studies investor trading behavior.')
sec('WHAT THEY FOUND','Prices react less initially to stale news, yet those reactions reverse more afterward. The October 2010 manuscript reports about <b>26 basis points</b> of difference in subsequent-week reversals in equal-weighted portfolio comparisons; the value-weighted figure is about 15. A basis point is 0.01%, so 26 basis points is 0.26%. Reversal is stronger when individual investors trade more actively. The effect weakens later in the sample.')
sec('A SIMPLE EXAMPLE - ILLUSTRATIVE, NOT PAPER DATA','Suppose a company discloses a legal dispute on Monday. On Thursday, a widely shared article repeats the same facts without a new ruling or updated financial estimate. If the stock falls again, the second reaction could be temporary. But a similar-looking article might instead reveal a larger potential loss. Counting repeated words may miss that difference. The important question is whether the information changed, not simply whether familiar phrases appeared.')
sec('WHAT THIS MEANS FOR OUR PROJECT','The proposed filter should compare the latest article with earlier coverage and identify the new facts, if any. An LLM could help explain that comparison, but we should require quotations from the supplied articles and allow an "unclear" answer. We should compare this method with a simpler word-overlap rule. If the LLM does not improve net results over that rule, its additional cost and complexity are hard to justify.')
add('<b>Limit:</b> 0.26% is a historical difference between portfolios, not the expected profit of every stale-news trade. A move caused by important new information may keep going.','small')
ref('Numerical source: October 2010 author manuscript, pp. 4, 7 and 24.','https://business.columbia.edu/sites/default/files-efs/pubfiles/3099/Tetlock%20Fit%20to%20Reprint%2010%2010.pdf')
ref('Published article record; DOI: 10.1093/rfs/hhq141.','https://business.columbia.edu/faculty/research/all-news-thats-fit-reprint-do-investors-react-stale-information')

page('PAPER 03 / USING AI TO READ FINANCIAL NEWS','Can an LLM help interpret a headline?','Lopez-Lira, Alejandro; Tang, Yuehua. <i>Can ChatGPT Forecast Stock Price Movements? Return Predictability and Large Language Models.</i> Reviewed version: arXiv v6, October 28, 2025; first posted 2023.')
sec('THE QUESTION IN PLAIN LANGUAGE','Can a language model recognize whether a headline is good or bad for a company, and does the stock continue moving in that direction after the news arrives?')
sec('WHAT THE AUTHORS ACTUALLY DID','The study covers 159,137 firm-headline-date observations across 4,123 U.S. companies, October 2021-May 2024. It combines news, RavenPack matching and market data. Models classify headlines as positive, negative or unclear. A portfolio buys positive-news stocks and shorts negative-news stocks. Overnight-news positions enter at the open and exit at the close.')
sec('WHAT THEY FOUND','The baseline overnight-news strategy reports a gross annualized <b>Sharpe ratio of 2.97</b>. With 10 basis points of round-trip trading costs, it drops to <b>1.29</b>; at 20 basis points, the strategy is unprofitable. These figures are from v6. The main mechanism is continued movement after news, called <b>drift</b>, rather than a rebound. High turnover makes trading costs especially important.')
sec('A SIMPLE EXAMPLE - ILLUSTRATIVE, NOT PAPER DATA','A headline might say a company "reports a loss, but raises its outlook." A simple negative-word count may focus on "loss." A language model might recognize that the improved outlook changes the meaning. That still does not establish a profitable trade: investors may already have noticed, and the price may already reflect the good news. Correctly understanding a headline and finding a trade with money left to earn are two different tasks.')
sec('WHAT THIS MEANS FOR OUR PROJECT','Use the model to explain what changed in the business, then combine that explanation with the price move. If a sharp decline follows important new bad news, avoid automatically buying the dip. If the article repeats known facts, investigate reversal instead. This proposed use differs from the paper\'s news-following portfolio. We must test it directly against the same price strategy without AI. Freeze the prompt and model version before testing; a modern model may already know historical outcomes.')
add('<b>How to read Sharpe:</b> it compares returns above cash with how much those extra returns vary. Higher is better on that measure. It does not measure the worst loss or guarantee future performance. Compare strategies over matching dates and assumptions.','small')
ref('Source: arXiv v6, Sections 4-6 and the cost analysis.','https://arxiv.org/html/2304.07619v6')

page('STRATEGY / NEWS REVERSAL','Buy an overreaction to old news','Proposed strategy: trade S&amp;P 500 stocks after sharp drops linked to repeated negative news.')
add('<b>Idea:</b> an alarming headline can attract fresh attention without changing what is known about a business. Buy only when a sharp fall accompanies repeated information and no important new facts. This combines the ideas on pages 1-3; it is an untested hypothesis.','body')
add('<b>1. Find an unusual drop.</b> Use stocks belonging to the S&amp;P 500 on that date. Subtract SPY\'s daily return from each stock\'s return. Flag a result at least two standard deviations below its own average over the previous 60 sessions. This helps separate company-specific falls from a broad market decline.','body')
add('<b>2. Require a news reason.</b> At 4:15 p.m. ET, compare that day\'s negative company coverage with its preceding ten stories. A fixed LLM must identify repeated facts, cite the supplied text and find no new material information. Skip missing history, conflicting articles and new earnings, guidance, legal or financing developments. A negative headline alone is not a buy signal.','body')
add('<b>3. Trade the reversal.</b> Buy at the next open only if no important new overnight facts appear. Allocate 5% per stock, at most 20% per sector and 100% overall; fill available slots by largest unusual drop and keep the rest in cash. No shorting or adding to existing positions. Sell at the fifth session\'s close, or next open after material news. Test costs of at least 0.05% per side.','body')
add('<b>What has actually been measured:</b> the existing 2006-2025 test uses only SPY prices, not this news rule. Its results and graphs below are a reference baseline, <b>not news-strategy performance</b>.','small')
rows=[['Measure','News reversal','Price-only baseline','SPY buy-and-hold']]
for label,key in [('Annualized return','cagr'),('Sharpe ratio','sharpe'),('Worst drawdown','max_drawdown')]:
 rows.append([label,'Not tested',num(S['strategy'][key]) if key=='sharpe' else pct(S['strategy'][key]),num(S['benchmark'][key]) if key=='sharpe' else pct(S['benchmark'][key])])
table(rows,[132,100,130,130])
story.append(Image(str(ROOT/'figures/compact_results.png'),width=492,height=172.2))
add('<b>Next evidence needed:</b> backtest timestamped news and historical constituents with a model that cannot know later outcomes. Compare this exact stock strategy with its news filter removed, a simple repeated-word filter, and SPY. Report net returns, Sharpe and worst drawdown on matching dates. No news-strategy Sharpe can be claimed from the price-only test.','small')
add('Baseline sources: Yahoo Finance dividend-adjusted SPY prices and <link href="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html" color="#087E8B"><u>Kenneth French daily cash returns</u></link>. Baseline rules and reproducible results remain in the companion data package.','small')

def footer(c,doc):
 c.setStrokeColor(colors.HexColor('#D6E1E7'));c.line(54,40,558,40)
 c.setFont('DV',7);c.setFillColor(GRAY)
 c.drawString(54,27,'ZANISTA.AI | RESEARCH AND PUBLIC-DATA BACKTEST | 30 OCTOBER 2026')
 c.drawRightString(558,27,f'{doc.page} / 4')
doc=SimpleDocTemplate(str(OUT),pagesize=letter,leftMargin=54,rightMargin=54,topMargin=38,bottomMargin=52,title='Zanista.ai - Research Explained and Reversal Backtest',author='Prepared for Zanista.ai')
doc.build(story,onFirstPage=footer,onLaterPages=footer)
r=PdfReader(str(OUT))
print('Pages:',len(r.pages))
for i,p in enumerate(r.pages,1):print(i,len(p.extract_text().split()),p.extract_text().splitlines()[0])
assert len(r.pages)==4
print(OUT)
