"""Fixed-rule, price-only SPY reversal baseline. No news signal is used.
Run with bundled Python; add /private/tmp/zanista_plot_deps to PYTHONPATH for charts.
"""
from pathlib import Path
import json, zipfile, re, hashlib, io
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'; RESULTS=ROOT/'results'; RESULTS.mkdir(exist_ok=True)
raw=json.loads((DATA/'spy_yahoo.json').read_text())['chart']['result'][0]
dates=pd.to_datetime(raw['timestamp'],unit='s',utc=True).tz_convert('America/New_York').normalize().tz_localize(None)
df=pd.DataFrame(raw['indicators']['quote'][0],index=dates)
df['adj_close']=raw['indicators']['adjclose'][0]['adjclose']
assert df.index.is_unique and df.index.is_monotonic_increasing
assert not df[['close','adj_close']].isna().any().any()
assert (df[['close','adj_close']]>0).all().all()
with zipfile.ZipFile(DATA/'ff_daily.zip') as z:
 txt=z.read(z.namelist()[0]).decode()
rows=[s for s in txt.splitlines() if re.match(r'^\d{8},',s)]
ff=pd.read_csv(io.StringIO('date,Mkt-RF,SMB,HML,RF\n'+'\n'.join(rows)))
ff.index=pd.to_datetime(ff.pop('date').astype(str),format='%Y%m%d')
df['rf']=ff.RF/100
df['spy_return']=df.adj_close.pct_change()
df['mean20']=df.adj_close.shift(1).rolling(20).mean()
df['sd20']=df.adj_close.shift(1).rolling(20).std(ddof=1)
df['z']=(df.adj_close-df.mean20)/df.sd20
df['decision_z']=df.z.shift(1)
df['signal_date']=pd.Series(df.index,index=df.index).shift(1)
sample=df.loc['2006-01-01':'2025-12-31'].copy()
assert len(sample)>5000 and not sample[['rf','spy_return','decision_z']].isna().any().any()

def simulate(data,side_bps=5):
 cost=side_bps/10000; pos=0; rows=[]; trades=[]; entry=None
 for n,(date,row) in enumerate(data.iterrows()):
  held=pos
  target=1 if pos==0 and row.decision_z<=-2 else (0 if pos==1 and row.decision_z>=0 else pos)
  if n==len(data)-1:target=0
  gross=held*row.spy_return+(1-held)*row.rf
  turnover=abs(target-held)
  net=(1+gross)*(1-cost*turnover)-1
  if target>held:
   entry={'signal_date':str(row.signal_date.date()),'entry_date':str(date.date()),'entry_adjusted_close':row.adj_close,'entry_row':n}
  if target<held:
   trades.append({**entry,'exit_signal_date':str(row.signal_date.date()),'exit_date':str(date.date()),'exit_adjusted_close':row.adj_close,'sessions_held':n-entry['entry_row'],'trade_return_net':row.adj_close/entry['entry_adjusted_close']*(1-cost)**2-1,'forced_end_exit':n==len(data)-1})
  rows.append((held,target,turnover,net));pos=target
 result=pd.DataFrame(rows,index=data.index,columns=['held','end_position','turnover','strategy'])
 result['benchmark']=data.spy_return
 # Both buy-and-hold entry and final sale incur the same per-side cost.
 result.iloc[0,result.columns.get_loc('benchmark')]=(1+result.benchmark.iloc[0])*(1-cost)-1
 result.iloc[-1,result.columns.get_loc('benchmark')]=(1+result.benchmark.iloc[-1])*(1-cost)-1
 result['rf']=data.rf
 return result,pd.DataFrame(trades)

def metrics(returns,rf):
 excess=returns-rf; wealth=(1+returns).cumprod()
 peak=np.maximum.accumulate(np.r_[1.,wealth.values])[1:]
 return dict(total_return=float(wealth.iloc[-1]-1),cagr=float(wealth.iloc[-1]**(252/len(returns))-1),sharpe=float(np.sqrt(252)*excess.mean()/excess.std(ddof=1)),volatility=float(np.sqrt(252)*returns.std(ddof=1)),max_drawdown=float((wealth/peak-1).min()),ending_10000=float(10000*wealth.iloc[-1]))

results,trades=simulate(sample)
# Independent vectorized return reconciliation and timing checks.
expected=(1+results.held*sample.spy_return+(1-results.held)*sample.rf)*(1-0.0005*results.turnover)-1
assert np.allclose(expected,results.strategy,atol=1e-14)
assert np.array_equal(results.held.iloc[1:].values,results.end_position.iloc[:-1].values)
assert ((results.held==0)|(results.held==1)).all()
assert (pd.to_datetime(trades.entry_date)>pd.to_datetime(trades.signal_date)).all()
assert trades.sessions_held.min()>=1
assert results.turnover.sum()==2*len(trades)
short,_=simulate(sample.iloc[:1000])
assert np.allclose(short.strategy.iloc[:-1],results.strategy.iloc[:999])
synthetic=sample.iloc[:50].copy();synthetic['decision_z']=1
never,_=simulate(synthetic,0)
assert np.allclose(never.strategy,synthetic.rf)

summary={name:metrics(results[name],results.rf) for name in ['strategy','benchmark']}
summary['context']={'start':str(results.index[0].date()),'end':str(results.index[-1].date()),'days':len(results),'round_trips':len(trades),'mean_sessions_held':float(trades.sessions_held.mean()),'invested_fraction':float(results.held.mean()),'trade_win_rate':float((trades.trade_return_net>0).mean()),'per_side_bps':5,'lookback':20,'entry_z':-2,'exit_z':0,'execution':'next session close','news_tested':False}
summary['later_period']={name:metrics(results.loc['2021':,name],results.loc['2021':,'rf']) for name in ['strategy','benchmark']}
annual=[]
for year,g in results.groupby(results.index.year):
 row={'year':int(year)}
 for name in ['strategy','benchmark']:
  for key,val in metrics(g[name],g.rf).items():row[name+'_'+key]=val
 row['excess_return']=row['strategy_total_return']-row['benchmark_total_return']
 annual.append(row)
annual=pd.DataFrame(annual)
sensitivity=[]
for roundtrip in [0,5,10,20]:
 r,_=simulate(sample,roundtrip/2)
 sensitivity.append({'roundtrip_bps':roundtrip,**metrics(r.strategy,r.rf)})
summary['cost_sensitivity']=sensitivity
summary['checks']=['No missing input prices or risk-free returns','Unique ascending dates','Every entry follows its signal date','Positions affect returns only after execution','Independent vectorized P&L reconciliation','Prefix-invariance test excludes terminal forced sale','Never-invested synthetic case earns cash return','Entries and exits reconcile to completed trades']
summary['provenance']={'downloaded':'2026-10-30','prices':'https://query1.finance.yahoo.com/v8/finance/chart/SPY?period1=1104537600&period2=1767225600&interval=1d&events=div%2Csplits','risk_free':'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_Factors_daily_CSV.zip','risk_free_header':txt.splitlines()[:4], 'sha256':{name:hashlib.sha256((DATA/name).read_bytes()).hexdigest() for name in ['spy_yahoo.json','ff_daily.zip']}}
sample.join(results.drop(columns='rf')).to_csv(RESULTS/'daily_backtest.csv',index_label='date')
annual.to_csv(RESULTS/'annual_metrics.csv',index=False)
trades.to_csv(RESULTS/'trade_log.csv',index=False)
pd.DataFrame(sensitivity).to_csv(RESULTS/'cost_sensitivity.csv',index=False)
(RESULTS/'summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))

if __name__=='__main__':
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 from matplotlib.ticker import FuncFormatter, PercentFormatter
 plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.spines.bottom':False,'axes.labelcolor':'#153047','text.color':'#153047','xtick.color':'#526372','ytick.color':'#526372','axes.titleweight':'bold','figure.facecolor':'white'})
 figdir=ROOT/'figures';figdir.mkdir(exist_ok=True)
 color={'strategy':'#087E8B','benchmark':'#DF8C37'}
 labels={'strategy':'Price-only reversal','benchmark':'S&P 500 buy-and-hold (SPY)'}
 wealth=(1+results[['strategy','benchmark']]).cumprod()*10000
 fig,axs=plt.subplots(2,1,figsize=(9,7),gridspec_kw={'height_ratios':[1.3,1]},sharex=True)
 for name in labels:
  axs[0].plot(wealth.index,wealth[name],color=color[name],lw=1.7,label=labels[name])
  values=wealth[name]/np.maximum.accumulate(np.r_[10000,wealth[name]])[1:]-1
  axs[1].plot(wealth.index,values,color=color[name],lw=1.2)
 axs[0].set_title('What happened to $10,000?',loc='left',pad=12)
 axs[0].yaxis.set_major_formatter(FuncFormatter(lambda v,_:f'${v/1000:,.0f}k'))
 axs[0].legend(loc='upper left',frameon=False,fontsize=9)
 axs[1].set_title('Loss from the previous high',loc='left',pad=12)
 axs[1].yaxis.set_major_formatter(PercentFormatter(1,decimals=0))
 for ax in axs:ax.grid(axis='y',alpha=.2)
 fig.tight_layout(pad=2)
 fig.savefig(figdir/'growth_drawdown.png',dpi=190,bbox_inches='tight');plt.close(fig)
 fig,axs=plt.subplots(2,1,figsize=(9,6.5),sharex=True)
 x=np.arange(len(annual));w=.38
 for i,name in enumerate(labels):
  axs[0].bar(x+(i-.5)*w,annual[name+'_total_return'],w,color=color[name],label=labels[name])
  axs[1].bar(x+(i-.5)*w,annual[name+'_sharpe'],w,color=color[name])
 axs[0].set_title('Calendar-year returns after costs',loc='left',pad=10)
 axs[0].yaxis.set_major_formatter(PercentFormatter(1,decimals=0));axs[0].legend(frameon=False,fontsize=9)
 axs[1].set_title('Year-by-year Sharpe: return above cash per unit of variability',loc='left',pad=10)
 axs[1].set_xticks(x);axs[1].set_xticklabels(annual.year,rotation=60,fontsize=8)
 for ax in axs:ax.axhline(0,color='#526372',lw=.6);ax.grid(axis='y',alpha=.15)
 fig.tight_layout(pad=2);fig.savefig(figdir/'annual_returns_sharpe.png',dpi=190,bbox_inches='tight');plt.close(fig)
