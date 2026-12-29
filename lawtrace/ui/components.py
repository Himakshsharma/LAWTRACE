"""HTML building blocks. Pure functions returning strings, so they can be unit-tested and previewed."""
from __future__ import annotations

import html

from .. import knowledge

e = html.escape

COMPONENT_CSS = """
/* brand */
.lt-brand{display:flex; align-items:center; gap:.7rem; min-width:0;}
.lt-brand svg{flex:none}
.lt-brand .word{line-height:1.12; min-width:0;}
.lt-brand b{font-family:var(--serif); font-weight:400; letter-spacing:.3em; font-size:1rem; color:var(--parchment); white-space:nowrap;}
.lt-brand .by{display:block; font-family:var(--serif); font-style:italic; font-size:.78rem; letter-spacing:.01em; color:var(--brass-hi); margin-top:.18rem; white-space:nowrap;}

/* gate hero */
.lt-hero{text-align:center; margin:clamp(3rem,15vh,9rem) auto 1.6rem; max-width:860px; padding:0 16px;}
.lt-hero h1{font-family:var(--serif) !important; font-size:clamp(2.6rem,8vw,5.6rem) !important; line-height:1.02 !important;
  letter-spacing:.06em; margin:0 0 1.1rem !important; padding:0 !important; text-shadow:0 2px 24px rgba(0,0,0,.6);
  animation:lt-track 1.6s cubic-bezier(.16,1,.3,1) both;}
@keyframes lt-track{from{letter-spacing:.42em; opacity:0}to{letter-spacing:.06em; opacity:1}}
.lt-hero .credit{font-family:var(--serif); font-style:italic; font-size:clamp(.95rem,1.6vw,1.1rem); color:var(--brass-hi); margin:-.4rem 0 1.1rem; text-shadow:0 1px 10px rgba(0,0,0,.7);}
.lt-hero .rule{width:120px; height:1.5px; margin:0 auto 1.3rem; background:var(--brass); transform-origin:center; animation:lt-rule 1.2s .6s cubic-bezier(.16,1,.3,1) both;}
@keyframes lt-rule{from{transform:scaleX(0)}to{transform:scaleX(1)}}
.lt-hero p{font-family:var(--serif); font-size:clamp(1.1rem,2.3vw,1.55rem); line-height:1.55; color:var(--parchment); margin:0 auto; max-width:30ch; text-shadow:0 1px 14px rgba(0,0,0,.7);}
.lt-gate-foot{display:flex; justify-content:space-between; align-items:flex-end; gap:1rem; margin-top:clamp(4rem,22vh,14rem); color:var(--muted); font-size:.84rem; flex-wrap:wrap;}
.lt-gate-foot .facts{color:var(--parchment); opacity:.9; text-align:right; max-width:52ch;}

/* page heading */
.lt-masthead{border:1px solid var(--line); border-radius:18px; padding:1.5rem 1.7rem; margin:.4rem 0 1.4rem;}
.lt-masthead h2{margin:0 0 .35rem !important; padding:0 !important; font-size:clamp(1.5rem,3vw,2.1rem) !important;}
.lt-masthead p{margin:0; color:var(--muted); max-width:68ch; font-size:.98rem;}
.lt-pagehead{display:flex; align-items:baseline; justify-content:space-between; gap:1rem; margin:.3rem 0 1rem;}
.lt-pagehead h2{margin:0 !important; padding:0 !important; font-size:1.55rem !important;}
.lt-pagehead p{margin:.25rem 0 0; color:var(--muted); font-size:.95rem; max-width:70ch;}

/* engine status */
.lt-engine{display:inline-flex; align-items:center; gap:.45rem; font-size:.8rem; color:var(--muted); white-space:nowrap;}
.lt-engine i{width:8px; height:8px; border-radius:50%; background:var(--med); box-shadow:0 0 0 3px rgba(224,168,60,.16);}
.lt-engine.on i{background:var(--ok); box-shadow:0 0 0 3px rgba(141,191,122,.16);}
.lt-engine b{font-weight:500; color:var(--parchment);}

/* answer meta */
.lt-meta{display:flex; flex-wrap:wrap; align-items:center; gap:.4rem .5rem; margin:.65rem 0 .2rem; font-family:var(--sans);}
.lt-badge{display:inline-flex; align-items:center; gap:.35rem; font-size:.74rem; line-height:1; padding:.32rem .6rem; border-radius:var(--r-pill);
  border:1px solid var(--line-strong); color:var(--muted); background:var(--ink-2);}
.lt-badge svg{width:12px; height:12px; flex:none;}
.lt-badge.law{color:var(--brass-hi); border-color:var(--brass-dim);}
.lt-badge.high{color:var(--ok); border-color:rgba(141,191,122,.4);}
.lt-badge.medium{color:var(--brass-hi); border-color:var(--brass-dim);}
.lt-badge.low, .lt-badge.none{color:var(--med); border-color:rgba(224,168,60,.4);}
.lt-badge.gen{color:var(--info); border-color:rgba(127,166,201,.4);}

/* trace */
.lt-trace{position:relative; padding:.2rem 0 .2rem 30px; margin-top:.2rem;}
.lt-trace::before{content:""; position:absolute; left:8px; top:10px; bottom:12px; width:1.5px;
  background:linear-gradient(var(--brass-hi), var(--brass) 60%, var(--brass-dim)); transform-origin:top; animation:lt-draw .9s cubic-bezier(.16,1,.3,1) both;}
@keyframes lt-draw{from{transform:scaleY(0)}to{transform:scaleY(1)}}
.lt-step{position:relative; margin:0 0 1.05rem;}
.lt-step::before{content:""; position:absolute; left:-27px; top:.32rem; width:11px; height:11px; border-radius:50%; background:var(--ink); border:1.5px solid var(--brass);}
.lt-step.end::before{background:var(--brass);}
.lt-step .k{font-size:.78rem; color:var(--muted); margin-bottom:.22rem;}
.lt-step .v{font-size:.9rem; color:var(--parchment); line-height:1.5;}
.lt-q{font-family:var(--serif); font-style:italic;}
.lt-pills{display:flex; flex-wrap:wrap; gap:.3rem;}
.lt-pills span{font-size:.74rem; padding:.16rem .5rem; border-radius:var(--r-pill); background:var(--brass-faint); color:var(--parchment);}
.lt-lanes{display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:.55rem;}
.lt-lane{background:var(--ink-2); border:1px solid var(--line); border-radius:10px; padding:.55rem .65rem;}
.lt-lane .t{font-size:.74rem; color:var(--muted); margin-bottom:.35rem;}
.lt-hit{display:grid; grid-template-columns:1fr auto; gap:.1rem .4rem; font-size:.78rem; margin:.2rem 0;}
.lt-hit span:first-child{overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
.lt-hit i{grid-column:1/3; height:3px; border-radius:2px; background:var(--brass-faint); overflow:hidden; font-style:normal;}
.lt-hit i b{display:block; height:100%; background:var(--brass); border-radius:2px;}
.lt-hit span:last-of-type{color:var(--quiet); font-variant-numeric:tabular-nums;}
.lt-stamps{display:flex; flex-wrap:wrap; gap:.4rem;}
.lt-stamp{font-family:var(--serif); font-size:.82rem; border:1.5px solid var(--brass); color:var(--brass-hi);
  border-radius:6px; padding:.12rem .5rem; transform:rotate(-1.2deg); background:rgba(217,169,58,.06);}
.lt-stamp:nth-child(2n){transform:rotate(.8deg);}
.lt-empty{color:var(--muted); font-size:.92rem; border:1px dashed var(--brass-dim); border-radius:12px; padding:1rem 1.1rem; line-height:1.6;}

/* document cards (sections, guides, concepts, cases) */
.lt-card{background:var(--ink-2); border:1px solid var(--line); border-radius:var(--r-card); padding:1rem 1.15rem; margin:0 0 .75rem;}
.lt-card .top{display:flex; justify-content:space-between; align-items:baseline; gap:.8rem; flex-wrap:wrap;}
.lt-card .cite{font-family:var(--serif); font-size:1.04rem; color:var(--parchment);}
.lt-act-tag{display:inline-flex; align-items:center; gap:.4rem; font-size:.74rem; color:var(--muted); white-space:nowrap;}
.lt-act-tag i{width:8px; height:8px; border-radius:50%; background:var(--c, var(--brass)); flex:none;}
.lt-card .ttl{color:var(--brass-hi); font-size:.92rem; margin:.15rem 0 .45rem;}
.lt-card .plain{font-family:var(--serif); font-size:.97rem; line-height:1.68; margin:0 0 .5rem; max-width:75ch;}
.lt-card details summary{cursor:pointer; color:var(--muted); font-size:.84rem; width:fit-content;}
.lt-card details summary:hover{color:var(--brass-hi);}
.lt-card details p{font-size:.9rem; color:var(--parchment); opacity:.92; margin:.45rem 0 0; line-height:1.72; max-width:78ch;}
.lt-card ol{margin:.4rem 0 .2rem 1.1rem; padding:0;}
.lt-card ol li{font-size:.92rem; margin:.25rem 0; line-height:1.6;}
.lt-card .meta{display:flex; gap:.9rem; flex-wrap:wrap; font-size:.8rem; color:var(--quiet); margin-top:.55rem;}
.lt-card .help{font-size:.84rem; color:var(--parchment); margin-top:.5rem;}
.lt-card .help b{color:var(--brass-hi); font-weight:500;}
.lt-tag{display:inline-block; font-size:.74rem; border:1px solid var(--brass-dim); border-radius:var(--r-pill); padding:.05rem .55rem; color:var(--muted);}

/* converter */
.lt-conv{display:grid; grid-template-columns:1fr auto 1fr; align-items:center; gap:1rem; background:var(--ink-2);
  border:1px solid var(--line); border-radius:var(--r-card); padding:1rem 1.2rem; margin-bottom:.7rem;}
.lt-conv .old{font-family:var(--serif); font-size:1.35rem; color:var(--muted); text-decoration:line-through; text-decoration-color:var(--high); text-decoration-thickness:1.5px;}
.lt-conv .new{font-family:var(--serif); font-size:1.6rem; color:var(--brass-hi); text-align:right;}
.lt-conv .arrow{width:clamp(40px,10vw,120px); height:1.5px; background:var(--brass); position:relative;}
.lt-conv .arrow::after{content:""; position:absolute; right:-1px; top:-4px; border:5px solid transparent; border-left:8px solid var(--brass); border-right:0;}
.lt-conv .topic{grid-column:1/4; color:var(--parchment); font-size:.92rem; opacity:.88;}
.lt-conv.gone .new{color:var(--high); font-size:1.1rem;}

/* cases timeline */
.lt-timeline{position:relative; padding-left:86px;}
.lt-timeline::before{content:""; position:absolute; left:64px; top:6px; bottom:6px; width:1.5px; background:var(--brass-dim);}
.lt-case{position:relative; margin-bottom:1rem;}
.lt-case .yr{position:absolute; left:-86px; top:.85rem; width:52px; text-align:right; font-family:var(--serif); color:var(--brass-hi); font-size:.95rem; font-variant-numeric:tabular-nums;}
.lt-case::before{content:""; position:absolute; left:-26px; top:1.05rem; width:9px; height:9px; border-radius:50%; background:var(--brass);}
.lt-case details{background:var(--ink-2); border:1px solid var(--line); border-radius:var(--r-card); padding:.8rem 1rem;}
.lt-case summary{cursor:pointer; list-style:none; font-family:var(--serif); font-size:1.04rem;}
.lt-case summary::-webkit-details-marker{display:none;}
.lt-case summary .area{font-family:var(--sans); font-size:.75rem; color:var(--muted); margin-left:.5rem;}
.lt-case details[open] summary{color:var(--brass-hi); margin-bottom:.5rem;}
.lt-case dl{display:grid; grid-template-columns:auto 1fr; gap:.35rem .9rem; margin:0; font-size:.92rem;}
.lt-case dt{color:var(--muted);} .lt-case dd{margin:0; line-height:1.6; max-width:75ch;}

/* maxim flashcards */
.lt-maxims{display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:.8rem;}
.lt-maxim{background:var(--ink-2); border:1px solid var(--line); border-radius:var(--r-card); padding:1.1rem 1.1rem 1rem; min-height:132px; transition:border-color .2s;}
.lt-maxim summary{cursor:pointer; list-style:none; font-family:var(--serif); font-style:italic; font-size:1.12rem; color:var(--parchment);}
.lt-maxim summary::-webkit-details-marker{display:none;}
.lt-maxim summary small{display:block; font-style:normal; font-family:var(--sans); font-size:.76rem; color:var(--quiet); margin-top:.5rem;}
.lt-maxim[open]{border-color:var(--brass);}
.lt-maxim[open] summary small{display:none;}
.lt-maxim .m{color:var(--brass-hi); font-family:var(--serif); margin:.55rem 0 .3rem;}
.lt-maxim .u{font-size:.86rem; color:var(--muted); line-height:1.55;}

/* clause check */
.lt-dial{width:150px; height:150px; border-radius:50%; display:grid; place-items:center; margin:.2rem auto .6rem;}
.lt-dial > div{width:118px; height:118px; border-radius:50%; background:var(--ink); display:grid; place-items:center; text-align:center;}
.lt-dial b{font-family:var(--serif); font-size:2.3rem; font-weight:400; line-height:1;}
.lt-dial span{font-size:.72rem; color:var(--muted);}
.lt-verdict{text-align:center; font-family:var(--serif); font-size:1.1rem;}
.lt-flag{border:1px solid var(--sev-line); background:var(--sev-bg); border-radius:var(--r-card); padding:.85rem 1.1rem; margin-bottom:.7rem;}
.lt-flag .h{display:flex; justify-content:space-between; gap:1rem; align-items:baseline;}
.lt-flag .h b{font-weight:600; font-size:.98rem;}
.lt-flag .h span{font-size:.76rem; color:var(--sev); border:1px solid var(--sev); border-radius:var(--r-pill); padding:.02rem .55rem; white-space:nowrap;}
.lt-flag q{display:block; font-family:var(--serif); font-style:italic; color:var(--parchment); opacity:.88; margin:.5rem 0; font-size:.92rem; quotes:"“" "”";}
.lt-flag p{font-size:.9rem; margin:.2rem 0 .45rem; color:var(--parchment);}
.lt-chip{display:inline-block; font-size:.76rem; border:1px solid var(--brass-dim); color:var(--brass-hi); border-radius:var(--r-pill); padding:.05rem .6rem; margin:0 .3rem .25rem 0; cursor:help;}

/* simplifier */
.lt-original{font-family:var(--serif); line-height:1.95; background:var(--ink-2); border:1px solid var(--line); border-radius:var(--r-card); padding:1rem 1.2rem;}
abbr.lt-jargon{text-decoration:none; border-bottom:1.5px dotted var(--brass); cursor:help; color:var(--brass-hi);}
.lt-plain{font-family:var(--serif); font-size:1.02rem; line-height:1.75;}
.lt-terms{display:grid; grid-template-columns:repeat(auto-fill,minmax(210px,1fr)); gap:.55rem;}
.lt-term{border:1px solid var(--line); border-radius:10px; padding:.55rem .75rem; background:var(--ink-2);}
.lt-term b{font-family:var(--serif); font-weight:400; color:var(--brass-hi);}
.lt-term div{font-size:.84rem; color:var(--muted); margin-top:.15rem;}

/* bare acts */
.lt-acts{display:grid; grid-template-columns:repeat(auto-fill,minmax(230px,1fr)); gap:.6rem; margin-bottom:1rem;}
.lt-act{border:1px solid var(--line); border-radius:10px; padding:.65rem .85rem; background:var(--ink-2);}
.lt-act b{font-family:var(--serif); font-weight:400; display:block; margin-bottom:.15rem;}
.lt-act span{font-size:.76rem; color:var(--muted);}
.lt-sotd{display:grid; grid-template-columns:auto 1fr; gap:1.2rem; align-items:center; border:1px solid var(--brass-dim); border-radius:18px; padding:1.1rem 1.3rem; margin-bottom:1.2rem; background:rgba(217,169,58,.05);}
.lt-sotd .num{font-family:var(--serif); font-size:2.6rem; color:var(--brass-hi); line-height:1;}
.lt-sotd .num small{display:block; font-family:var(--sans); font-size:.72rem; color:var(--muted); margin-top:.3rem;}
.lt-sotd h4{margin:0 0 .25rem !important; padding:0 !important; font-size:1.1rem !important;}
.lt-sotd p{margin:0; font-size:.93rem; color:var(--parchment); opacity:.92;}

/* study */
.lt-score{font-family:var(--serif); font-size:2rem; color:var(--brass-hi);}
.lt-explain{font-size:.88rem; color:var(--muted); background:var(--ink-2); border:1px solid var(--line); border-radius:10px; padding:.5rem .75rem; margin:.25rem 0 1rem;}
.lt-note{border:1px solid var(--line); border-radius:var(--r-card); background:var(--ink-2); padding:.85rem 1rem; margin-bottom:.6rem;}
.lt-note h5{margin:0 0 .2rem !important; padding:0 !important; font-family:var(--serif) !important; font-weight:400; font-size:1rem; color:var(--parchment);}
.lt-note small{color:var(--quiet); font-size:.76rem;}

/* document chat */
.lt-docsum{border:1px solid var(--line); border-radius:var(--r-card); background:var(--ink-2); padding:1rem 1.15rem; margin-bottom:1rem;}
.lt-docsum h4{margin:0 0 .5rem !important; padding:0 !important; font-size:1.05rem !important;}
.lt-docsum ul{margin:.2rem 0 .4rem 1.1rem; padding:0;}
.lt-docsum li{font-family:var(--serif); font-size:.94rem; line-height:1.62; margin:.25rem 0;}
.lt-facts{display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:.6rem; margin-top:.7rem;}
.lt-facts div{font-size:.84rem;}
.lt-facts b{display:block; color:var(--muted); font-weight:500; font-size:.76rem; margin-bottom:.2rem;}
.lt-passage{border:1px solid var(--line); border-radius:10px; padding:.6rem .8rem; margin:.4rem 0; font-size:.88rem; line-height:1.6;}
.lt-passage b{color:var(--brass-hi); font-weight:500; margin-right:.4rem;}

/* about: pipeline and lab */
.lt-pipe{display:flex; flex-wrap:wrap; align-items:center; gap:.5rem 0; margin:.6rem 0 1.2rem;}
.lt-pipe span{border:1px solid var(--brass-dim); border-radius:8px; padding:.38rem .72rem; font-size:.84rem; background:var(--ink-2);}
.lt-pipe i{display:inline-block; width:22px; height:1.5px; background:var(--brass); position:relative; margin:0 .25rem;}
.lt-pipe i::after{content:""; position:absolute; right:-1px; top:-3.5px; border:4px solid transparent; border-left:6px solid var(--brass); border-right:0;}
.lt-bars{display:grid; gap:.45rem; margin:.4rem 0 1rem;}
.lt-bar{display:grid; grid-template-columns:minmax(140px,190px) 1fr 3.5rem; align-items:center; gap:.7rem; font-size:.84rem;}
.lt-bar .track{height:14px; background:var(--brass-faint); border-radius:0 4px 4px 0; overflow:hidden;}
.lt-bar .fill{height:100%; background:rgba(217,169,58,.55); border-radius:0 4px 4px 0;}
.lt-bar.best .fill{background:var(--brass);}
.lt-bar.best span:first-child{color:var(--brass-hi);}
.lt-bar .val{font-variant-numeric:tabular-nums; text-align:right; color:var(--parchment);}
.lt-table{width:100%; border-collapse:collapse; font-size:.86rem; margin:.4rem 0 1rem;}
.lt-table th{text-align:left; color:var(--muted); font-weight:500; padding:.45rem .5rem; border-bottom:1px solid var(--line-strong);}
.lt-table td{padding:.45rem .5rem; border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums;}
.lt-table tr.best td{color:var(--brass-hi);}

/* persistent disclaimer */
.lt-disclaimer{position:fixed; left:0; right:0; bottom:0; z-index:99; text-align:center; font-size:.76rem; color:var(--muted);
  background:rgba(5,7,11,.94); border-top:1px solid var(--line); padding:.4rem 16px;}
.lt-disclaimer b{color:var(--brass-hi); font-weight:500;}

@media (max-width:760px){
  .lt-conv{grid-template-columns:1fr; text-align:left;}
  .lt-conv .new{text-align:left;}
  .lt-conv .arrow{transform:rotate(90deg); margin:.4rem 0 .4rem 1rem; width:40px;}
  .lt-timeline{padding-left:24px;} .lt-timeline::before{left:6px;}
  .lt-case .yr{position:static; text-align:left; width:auto; margin-bottom:.2rem;} .lt-case::before{left:-22px;}
  .lt-sotd{grid-template-columns:1fr;}
  .lt-bar{grid-template-columns:1fr 3rem;} .lt-bar .track{grid-column:1/3; order:3;}
  .lt-gate-foot .facts{text-align:left;}
}
"""

ICONS = {  # 24px outline icons, 1.75 stroke (Lucide-style geometry, authored inline)
    "book": '<path d="M4 19.5V5a2 2 0 0 1 2-2h14v16H6a2 2 0 0 0-2 2.5Z"/><path d="M8 7h8"/>',
    "check": '<path d="m5 12 4.5 4.5L19 7"/>',
    "alert": '<path d="M12 9v4"/><path d="M12 17h.01"/><path d="M10.3 3.9 2.6 17.5A2 2 0 0 0 4.3 20.5h15.4a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/>',
    "spark": '<path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.8 2.8M15.6 15.6l2.8 2.8M5.6 18.4l2.8-2.8M15.6 8.4l2.8-2.8"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
    "chat": '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/>',
    "route": '<circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M8 19h7a3 3 0 0 0 0-6H9a3 3 0 0 1 0-6h7"/>',
}


def icon(name: str) -> str:
    return (f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>')


def brand(size: int = 34, word: bool = True) -> str:
    # Outlined monogram: an "L" and a "T" sharing one stroke, like a ruled margin.
    svg = (f'<svg width="{size}" height="{size}" viewBox="0 0 40 40" fill="none" stroke="#D9A93A" stroke-width="3" '
           'stroke-linecap="square" aria-hidden="true"><path d="M6 5v30h13"/><path d="M14 5h22M25 5v30"/>'
           '<path d="M14 13h6" stroke-width="2.4"/></svg>')
    word_html = '<div class="word"><b>LAWTRACE</b><span class="by">by Himaksh Sharma</span></div>' if word else ""
    return f'<div class="lt-brand" aria-label="LAWTRACE by Himaksh Sharma">{svg}{word_html}</div>'


def gate_hero() -> str:
    return ('<div class="lt-hero"><h1>LAWTRACE</h1><div class="credit">Founded and created by Himaksh Sharma</div><div class="rule"></div>'
            '<p>Every question about Indian law, traced to the section that answers it.</p></div>')


def gate_foot() -> str:
    s = knowledge.stats()
    facts = (f"{s['acts']} Acts, from the Constitution to the Code on Wages, {s['section']} provisions, "
             f"{s['guide']} step-by-step guides and {s['case']} landmark cases. Ask in English or Hindi.")
    return (f'<div class="lt-gate-foot"><div>Supreme Court of India, Tilak Marg, New Delhi</div>'
            f'<div class="facts">{e(facts)}</div></div>')


def masthead(title: str, lede: str) -> str:
    return f'<div class="lt-masthead"><h2>{e(title)}</h2><p>{e(lede)}</p></div>'


def pagehead(title: str, lede: str = "") -> str:
    p = f"<p>{e(lede)}</p>" if lede else ""
    return f'<div class="lt-pagehead"><div><h2>{e(title)}</h2>{p}</div></div>'


def disclaimer() -> str:
    return ('<div class="lt-disclaimer"><b>Information, not legal advice.</b> Provisions are summarised for study; '
            'check the official text on India Code before relying on them. Free legal aid: NALSA helpline 15100.</div>')


def engine_status(label: str, available: bool) -> str:
    text = label if available else "Offline engine"
    return f'<div class="lt-engine{" on" if available else ""}" title="Answer engine"><i></i><b>{e(text)}</b></div>'


ROUTE_BADGE = {
    "legal": ("law", "book", "From the law library"),
    "partial": ("low", "alert", "Partial match in the library"),
    "general": ("gen", "globe", "General answer"),
    "smalltalk": ("", "chat", "LAWTRACE"),
    "utility": ("", "spark", "Quick answer"),
    "crisis": ("", "alert", "Support"),
}
CONF_LABEL = {"high": "High confidence", "medium": "Good match", "low": "Weak match", "none": "No match"}


def answer_meta(route: str, confidence: str = "", engine: str = "", followup: bool = False, web: bool = False) -> str:
    cls, ic, text = ROUTE_BADGE.get(route, ("", "chat", route))
    if route == "general" and web:
        text = "General answer from Wikipedia"
    badges = [f'<span class="lt-badge {cls}">{icon(ic)}{e(text)}</span>']
    if route in ("legal", "partial") and confidence:
        badges.append(f'<span class="lt-badge {confidence}">{icon("check" if confidence in ("high", "medium") else "alert")}{CONF_LABEL.get(confidence, confidence)}</span>')
    if followup:
        badges.append(f'<span class="lt-badge">{icon("route")}Follow-up understood</span>')
    if engine and route not in ("smalltalk", "utility", "crisis"):
        badges.append(f'<span class="lt-badge">{icon("spark")}{e(engine)}</span>')
    return '<div class="lt-meta">' + "".join(badges) + "</div>"


def _hits(items: list[dict]) -> str:
    if not items:
        return '<div class="lt-hit"><span>No match</span><span></span></div>'
    top = max(i["score"] for i in items) or 1
    return "".join(f'<div class="lt-hit"><span title="{e(i["cite"])}">{e(i["cite"])}</span><span>{i["score"]:.2f}</span>'
                   f'<i><b style="width:{max(6, 100 * i["score"] / top):.0f}%"></b></i></div>' for i in items[:4])


LANE_NAMES = {"BM25": "Exact words (BM25)", "TF-IDF": "Word shapes (TF-IDF)", "LSA": "Meaning (LSA)", "Dense": "Meaning (embeddings)",
              "Expanded": "Everyday → legal terms"}
KIND_NAMES = {"procedural": "a how-to question", "definitional": "a 'what is' question", "penalty": "a punishment question",
              "case": "a case-law question", "general": "a general legal question"}


def trace_html(t: dict | None) -> str:
    if not t:
        return ('<div class="lt-empty">Ask a question and LAWTRACE draws its path here: how it read your words, '
                'what each search found, and which sources the answer rests on.</div>')
    steps = [f'<div class="lt-step"><div class="k">Your question</div><div class="v lt-q">“{e(t.get("question") or t["query"])}”</div></div>']
    if t.get("followup") and t.get("resolved"):
        steps.append(f'<div class="lt-step"><div class="k">Follow-up, read with the earlier topic</div><div class="v">{e(t["resolved"][:160])}</div></div>')
    if t.get("lang") and t["lang"] != "en":
        steps.append(f'<div class="lt-step"><div class="k">Language bridge</div><div class="v">Read in {"Hindi" if t["lang"] == "hi" else "Punjabi"} and searched in English.</div></div>')
    understood = [f"Treated as {KIND_NAMES.get(t.get('kind', 'general'), 'a legal question')}"]
    if t.get("expanded_terms"):
        understood.append("and added these legal terms:")
    pills = "".join(f"<span>{e(x)}</span>" for x in t.get("expanded_terms", [])[:6])
    steps.append(f'<div class="lt-step"><div class="k">Understanding</div><div class="v">{e(" ".join(understood))}</div>'
                 + (f'<div class="lt-pills" style="margin-top:.35rem">{pills}</div>' if pills else "") + "</div>")
    if t.get("conversions"):
        steps.append('<div class="lt-step"><div class="k">Old law converted</div><div class="v">' + "<br>".join(e(n) for n in t["conversions"]) + "</div></div>")
    elif t.get("references"):
        steps.append(f'<div class="lt-step"><div class="k">Direct reference spotted</div><div class="v">{e(", ".join(t["references"]))}</div></div>')
    if t.get("act_filter") and t["act_filter"] != "All":
        steps.append(f'<div class="lt-step"><div class="k">Searching only</div><div class="v">{e(t["act_filter"])}</div></div>')
    lanes = t.get("lanes", {})
    lane_html = "".join(f'<div class="lt-lane"><div class="t">{e(LANE_NAMES.get(n, n))}</div>{_hits(v)}</div>' for n, v in lanes.items())
    steps.append(f'<div class="lt-step"><div class="k">{len(lanes)} searches, side by side</div><div class="lt-lanes">{lane_html}</div></div>')
    steps.append(f'<div class="lt-step"><div class="k">Merged by rank fusion, reranked in {t.get("ms", 0):.0f} ms</div><div class="v">{_hits(t["final"])}</div></div>')
    if t.get("confident"):
        stamps = "".join(f'<span class="lt-stamp">{e(f["cite"])}</span>' for f in t["final"][:3])
        steps.append(f'<div class="lt-step end"><div class="k">Sources the answer rests on</div><div class="lt-stamps">{stamps}</div></div>')
    else:
        steps.append('<div class="lt-step end"><div class="k">Result</div><div class="v">No source matched strongly, so LAWTRACE said so instead of guessing.</div></div>')
    return '<div class="lt-trace">' + "".join(steps) + "</div>"


def _act_tag(d: dict) -> str:
    a = knowledge.acts().get(d.get("act", ""), {})
    if not a:
        return ""
    return f'<span class="lt-act-tag" style="--c:{a.get("colour", "#D9A93A")}"><i></i>{e(a["name"])}, {a["year"]}</span>'


def source_card(c: dict, open_text: bool = False) -> str:
    t = c.get("type", "section")
    if t == "guide":
        return guide_card(c)
    if t == "case":
        return (f'<div class="lt-card"><div class="top"><span class="cite">{e(c["name"])} ({c["year"]})</span>'
                f'<span class="lt-act-tag"><i></i>{e(c["area"])} case</span></div>'
                f'<p class="plain" style="margin-top:.4rem">{e(c["why"])}</p>'
                f'<details><summary>Facts and holding</summary><p><b>Facts:</b> {e(c["facts"])}</p><p><b>Held:</b> {e(c["held"])}</p></details></div>')
    if t in ("concept", "maxim", "term"):
        label = {"concept": "Concept", "maxim": "Latin maxim", "term": "Legal term"}[t]
        body = c["text"] if t == "concept" else f'{c["plain"]} {c["text"] if t == "maxim" else ""}'
        return (f'<div class="lt-card"><div class="top"><span class="cite">{e(c["title"])}</span>'
                f'<span class="lt-act-tag"><i></i>{label}</span></div><p class="plain" style="margin-top:.4rem">{e(body.strip())}</p></div>')
    plain = f'<p class="plain">{e(c["plain"])}</p>' if c.get("plain") else ""
    link = f'<a href="{e(c["source_url"])}" target="_blank" rel="noopener">Official text on India Code</a>' if c.get("source_url") else ""
    label = "Statutory summary" if c.get("origin") == "curated" else "Text from the act"
    return (f'<div class="lt-card"><div class="top"><span class="cite">{e(knowledge.cite(c))}</span>{_act_tag(c)}</div>'
            f'<div class="ttl">{e(c["title"])}</div>{plain}'
            f'<details{" open" if open_text else ""}><summary>{label}</summary><p>{e(c["text"])}</p></details>'
            f'<div class="meta">{link}{"<span>Mentioned in your question</span>" if c.get("referenced") else ""}</div></div>')


def guide_card(g: dict, open_steps: bool = False) -> str:
    steps = g.get("steps", [])
    refs = [knowledge.by_id()[r] for r in g.get("refs", []) if r in knowledge.by_id()]
    chips = "".join(f'<span class="lt-chip" title="{e(r["plain"])}">{e(knowledge.cite(r))}</span>' for r in refs)
    helplines = f'<div class="help"><b>Helplines and portals:</b> {e(" · ".join(g["helplines"]))}</div>' if g.get("helplines") else ""
    return (f'<div class="lt-card"><div class="top"><span class="cite">{e(g["title"])}</span><span class="lt-act-tag"><i></i>Step-by-step guide</span></div>'
            f'<p class="plain" style="margin-top:.4rem">{e(g.get("plain") or g.get("summary", ""))}</p>'
            f'<details{" open" if open_steps else ""}><summary>{len(steps)} steps</summary><ol>' + "".join(f"<li>{e(s)}</li>" for s in steps) + "</ol></details>"
            f'{helplines}<div class="meta">{chips}</div></div>')


def conversion_card(r: dict) -> str:
    gone = r["new_sec"] == "—"
    new = "Not in the new law" if gone else f'{r["new"]} {r["new_sec"]}'
    return (f'<div class="lt-conv{" gone" if gone else ""}"><div class="old">{e(r["old"])} {e(r["old_sec"])}</div>'
            f'<div class="arrow" aria-hidden="true"></div><div class="new">{e(new)}</div><div class="topic">{e(r["topic"])}</div></div>')


def case_timeline(cases: list[dict]) -> str:
    items = []
    for c in cases:
        arts = ", ".join(f"Art. {a}" for a in c["articles"]) or "None listed"
        items.append(f'<div class="lt-case"><div class="yr">{c["year"]}</div><details><summary>{e(c["name"])}'
                     f'<span class="area">{e(c["area"])}</span></summary><dl><dt>Facts</dt><dd>{e(c["facts"])}</dd>'
                     f'<dt>Held</dt><dd>{e(c["held"])}</dd><dt>Why it matters</dt><dd>{e(c["why"])}</dd>'
                     f'<dt>Provisions</dt><dd>{e(arts)}</dd></dl></details></div>')
    return '<div class="lt-timeline">' + "".join(items) + "</div>"


def maxim_cards(ms: list[dict]) -> str:
    return '<div class="lt-maxims">' + "".join(
        f'<details class="lt-maxim"><summary>{e(m["term"])}<small>Tap to reveal</small></summary>'
        f'<div class="m">{e(m["meaning"])}</div><div class="u">{e(m["use"])}</div></details>' for m in ms) + "</div>"


def score_dial(score: int, verdict: str) -> str:
    col = "var(--ok)" if score >= 80 else "var(--med)" if score >= 50 else "var(--high)"
    return (f'<div class="lt-dial" style="background:conic-gradient({col} {score * 3.6}deg, var(--ink-3) 0)">'
            f'<div><div><b>{score}</b><br><span>fairness score</span></div></div></div>'
            f'<div class="lt-verdict" style="color:{col}">{e(verdict)}</div>')


SEV = {"High": ("var(--high)", "rgba(226,105,75,.38)", "rgba(226,105,75,.06)"),
       "Medium": ("var(--med)", "rgba(224,168,60,.38)", "rgba(224,168,60,.05)"),
       "Info": ("var(--info)", "rgba(127,166,201,.38)", "rgba(127,166,201,.05)")}


def flag_card(f) -> str:
    col, line, bg = SEV[f.severity]
    chips = ""
    for ref in f.refs:
        c = knowledge.by_id().get(ref)
        if c:
            chips += f'<span class="lt-chip" title="{e(c["plain"])}">{e(knowledge.cite(c))}</span>'
    return (f'<div class="lt-flag" style="--sev:{col};--sev-line:{line};--sev-bg:{bg}"><div class="h"><b>{e(f.rule)}</b><span>{e(f.severity)}</span></div>'
            f'<q>{e(f.clause)}</q><p>{e(f.why)}</p>{chips}</div>')


def term_cards(terms: list[tuple[str, str, str]]) -> str:
    return '<div class="lt-terms">' + "".join(
        f'<div class="lt-term"><b>{e(t)}</b><div>{e(m)}</div></div>' for t, _, m in terms) + "</div>"


def act_cards(category: str | None = None) -> str:
    counts: dict[str, int] = {}
    for c in knowledge.chunks():
        counts[c["act"]] = counts.get(c["act"], 0) + 1
    acts = [(k, a) for k, a in knowledge.acts().items() if not category or a.get("category") == category]
    return '<div class="lt-acts">' + "".join(
        f'<div class="lt-act"><b>{e(a["name"])}</b><span class="lt-act-tag" style="--c:{a["colour"]}"><i></i>{e(a.get("category", ""))}, {a["year"]}, '
        f'{counts.get(k, 0)} {"articles" if a["unit"] == "Article" else "sections"}</span></div>' for k, a in acts) + "</div>"


def section_of_day(c: dict) -> str:
    unit = "Article" if c.get("unit") == "Article" else "Section"
    return (f'<div class="lt-sotd"><div class="num">{e(c["section"])}<small>{e(c["act"])}, {unit.lower()} of the day</small></div>'
            f'<div><h4>{e(c["title"])}</h4><p>{e(c["plain"])}</p></div></div>')


def note_card(n: dict) -> str:
    return f'<div class="lt-note"><h5>{e(n["title"])}</h5><small>{e(n.get("source", ""))}, saved {e(n.get("time", ""))}</small></div>'


def doc_summary(name: str, s: dict) -> str:
    pts = "".join(f"<li>{e(p.replace('*', ''))}</li>" for p in s["key_points"]) or "<li>No clear sentences found.</li>"

    def fact(label, items):
        return f'<div><b>{label}</b>{e(", ".join(items)) if items else "None found"}</div>'

    return (f'<div class="lt-docsum"><h4>{e(name)}</h4><div style="color:var(--muted);font-size:.82rem;margin-bottom:.5rem">'
            f'{s["pages"]} page{"s" if s["pages"] != 1 else ""}, about {s["words"]:,} words</div><ul>{pts}</ul>'
            f'<div class="lt-facts">{fact("Sections cited", s["sections"])}{fact("Articles cited", s["articles"])}'
            f'{fact("Dates", s["dates"])}{fact("Amounts", s["amounts"])}{fact("Legal terms", s["terms"])}</div></div>')


def passages(hits) -> str:
    return "".join(f'<div class="lt-passage"><b>p. {p.page}</b>{e(" ".join(p.text.split()[:70]))}…</div>' for p, _ in hits)


def pipeline() -> str:
    steps = ["Question (English, Hindi, Hinglish)", "Small talk, safety and follow-up resolution", "Language bridge and legal-term expansion",
             "BM25 · TF-IDF · LSA retrieval", "Weighted rank fusion and rerank", "Confidence gate and routing",
             "Answer with citations (AI engine or offline)", "Citation check"]
    return '<div class="lt-pipe">' + '<i aria-hidden="true"></i>'.join(f"<span>{e(s)}</span>" for s in steps) + "</div>"


def ablation_bars(rows: list[dict], split: str = "test", metric: str = "hit@1") -> str:
    out = []
    for r in rows:
        v = r[split][metric]
        cls = " best" if "full" in r["name"].lower() else ""
        out.append(f'<div class="lt-bar{cls}" title="{e(r["name"])}: {metric} {v:.1%}, MRR {r[split]["mrr"]:.3f}">'
                   f'<span>{e(r["name"])}</span><div class="track"><div class="fill" style="width:{100 * v:.1f}%"></div></div>'
                   f'<span class="val">{v:.0%}</span></div>')
    return '<div class="lt-bars" role="img" aria-label="Hit at 1 by retrieval configuration">' + "".join(out) + "</div>"


def ablation_table(rows: list[dict], split: str = "test") -> str:
    head = "<tr><th>Configuration</th><th>Hit@1</th><th>Hit@3</th><th>Hit@5</th><th>MRR</th><th>Latency</th></tr>"
    body = "".join(
        f'<tr class="{"best" if "full" in r["name"].lower() else ""}"><td>{e(r["name"])}</td><td>{r[split]["hit@1"]:.1%}</td>'
        f'<td>{r[split]["hit@3"]:.1%}</td><td>{r[split]["hit@5"]:.1%}</td><td>{r[split]["mrr"]:.3f}</td><td>{r[split]["ms_per_query"]} ms</td></tr>'
        for r in rows)
    return f'<table class="lt-table">{head}{body}</table>'
