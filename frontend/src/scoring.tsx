import {useState} from 'react'
import {cash,num,signed,tone,type Market,type Complete} from './lib'

const factors:Record<string,string>={
  momentum:'Price momentum',relative:'Relative strength',volume:'Volume & accumulation',
  fundamentals:'Fundamentals',sector:'Sector strength',breakout:'Breakout quality',
  market:'Market condition',liquidity:'Liquidity',
}

export function BroadScore({stock,market}:{stock:Complete;market:Market}){
  const score=stock.broad
  const {version,weights,error}=market.ranking
  return <section className="broad-detail" aria-label="Broad score">
    <div className="section-head"><h2>Broad score</h2><b className="purple">{score?num(score.total,1)+' / 100':'Unavailable'}</b></div>
    {score?<><small>{version} · Experimental · {score.coverage}% data coverage</small>
      <p>This score ranks stocks. It does not estimate win probability or change setup levels.
        {score.missing.length>0&&' Missing factors receive half their weight and reduce coverage.'}</p>
      {Object.entries(weights).map(([key,weight])=><div className="factor" key={key}>
        <div><b>{factors[key]}</b><small className={score.missing.includes(key)?'amber':''}>{score.evidence[key]}</small></div>
        <div><b>{num(score.points[key],1)} / {weight}</b>
          <div className="factor-bar"><div className={score.missing.includes(key)?'neutral':''} style={{width:score.points[key]/weight*100+'%'}}/></div></div>
      </div>)}
      <small>Only dated filings available before the close are eligible. The live ratios below are excluded.</small>
    </>:<p>{error||(!market.condition?'Check the optional backtest inputs.':'Requires 51 consecutive usable sessions.')}</p>}
  </section>
}

type Stats={trades:number;net:number;drawdown:number;expectancy:number|null;open:number;stale:number}
export type Ranking={version:string;top:number;bands:string[];profiles:Record<string,Record<string,number>>}
export type Study={candidates:number;dated:number;results:Record<string,Record<string,Stats>>}

export function ScoreStudy({study,ranking}:{study:Study;ranking:Ranking}){
  const [gate,setGate]=useState('All')
  const results=study.results[gate]
  const {profiles,top,bands}=ranking
  const models:Record<string,string>={score:'Setup score',broad:'Broad score',momentumTilt:'More momentum',sectorTilt:'More sector strength'}
  function row(key:string,label:string){
    const r=results[key]
    return <tr key={key}><td>{label}</td><td>{r.trades}</td>
      <td>{r.expectancy===null?'—':cash(r.expectancy)}</td>
      <td className={tone(r.net)}>{r.trades||r.open?signed(r.net):'—'}</td>
      <td>{r.trades||r.open?signed(r.drawdown):'—'}</td></tr>
  }
  function header(text:string){
    return <thead><tr><th>{text}</th><th>Closed trades</th><th>Mean net P&L</th><th>Net return</th><th>Max drawdown</th></tr></thead>
  }
  return <section className="card table-card report exposure study" aria-label="Score study">
    <div className="section-head"><h2>Score comparison · top {top}</h2>
      <select aria-label="Market condition for score study" value={gate} onChange={e=>setGate(e.target.value)}>
        {Object.keys(study.results).map(k=><option key={k} value={k}>{k==='All'?'All conditions':k}</option>)}
      </select>
    </div>
    <div className="note">Each model ranks the same candidates above SMA50, without the usual 65-point minimum.
      Each row simulates a separate portfolio using up to {top} candidates per close, subject to cash, slots and triggers.
      The condition filter applies to new entries only. Mean net P&L is per closed trade.</div>
    <div className="scroll"><table>{header('Ranking rule')}<tbody>
      {Object.entries(models).map(([key,label])=>row(key,label))}
    </tbody></table></div>
    <div className="note">Momentum / sector weights: {Object.entries(profiles).map(([key,p])=>
      `${models[key]} ${p.momentum}% / ${p.sector}%`).join(' · ')}. Other weights stay fixed. Small samples and repeated tests can mislead.</div>
    <details><summary>Compare score bands</summary>
      <div className="scroll"><table>{header('Top '+top+' within band')}<tbody>
        {bands.map(band=>['score','broad'].map(key=>row(key+':'+band,models[key]+' · '+band)))}
      </tbody></table></div>
    </details>
    <div className="note">{ranking.version} · Across all conditions, {num(study.dated,0)} of {num(study.candidates,0)} candidate observations had dated fundamentals.
      Missing factors receive half weight. Sector labels use the current industry list.
      {Object.values(results).some(r=>r.stale>0)&&<div className="amber">Some prices were carried forward. Check open positions and missing marks in the export.</div>}
    </div>
  </section>
}
