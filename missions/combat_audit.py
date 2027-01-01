"""South Bay combined attack scenarios. Run with python -m missions.combat_audit."""
from missions.levels.rich_start import RichStart
from missions.simulation.air import (
    AA, HP, LANES, SIZES, lane, buildings, AirModel, weapon, windows, through, approaches, Raid,
    raids, network, screen, ranking, losses, front, stress_front,
)


def review(m,cls=RichStart):
    """Opening salvo, screen removals, damage retention and timing sensitivity."""
    from .simulation.ground import Corridor, GroundModel

    sites = network(m)
    ships,tracks = screen(m,sites)
    guns = front(m,sites)
    runs = list(raids(m,sites,targets=guns))
    print(f'前沿炮位 {len(guns)}，航线与目标组合 {len(runs)}。以下为各路可被拆的炮位数，顺序西、中、东。')
    stats = {'routes':len(runs)}
    for j,k in enumerate(SIZES):
        hits = ranking(runs,j)
        stats[k] = losses(m,hits)
        direct = losses(m,ranking((r for r in runs if r.route=='直飞'),j))
        print(k,'架',stats[k],'仅直飞',direct,'首击可命中',losses(m,hits,1))
    hits = ranking(runs,1)
    # Fresh aircraft each sortie, same vulnerable target. The guns do not
    # repair. Each salvo is independent, with all AA weapons ready to fire.
    for k in (2,3):
        stats[f'x{k}'] = losses(m,{p:n*k for p,n in hits.items()})
        print(k,'轮各 8 架，重复攻击同一门炮',stats[f'x{k}'])
    variants = [
        ('撤去神盾和前沿履带车',ships|tracks,AirModel()), ('只加舰艇',tracks,AirModel()),
        ('只加车辆',ships,AirModel()), ('快速防空',(),AirModel(flak_delay=30,sam_delay=30,split=True)),
        ('慢速防空',(),AirModel(flak_delay=60,sam_delay=60)),
        ('密集编队',(),AirModel(interval=3)), ('分散编队',(),AirModel(interval=12)),
    ]
    for label,removed,model in variants:
        hits = ranking(raids(m,sites,model,(8,),removed,guns),0)
        stats[label] = losses(m,hits)
        print('8 架',label,stats[label])
    rear = [p for p,n in sites.items() if n=='NANRCT' or (n=='GTGCAN' and p not in guns)]
    deep = list(raids(m,sites,targets=rear))
    for n in ('GTGCAN','NANRCT'):
        print('后方',n, '按 1/8/16/32 架',
              [sum(value*(150 if n=='NANRCT' else 200)>=HP[n] for p,value in ranking(deep,j).items()
                   if sites[p]==n) for j in range(len(SIZES))])
    extra = list(raids(m,sites,sizes=(1,8),alternate=True))
    print('交叉检查',len(extra),'条航线，单机可命中',sum(r.released[0]>0 for r in extra),
          '条，8 架可拆',sum(r.released[1]*(150 if sites[r.target]=='NANRCT' else 200)
                          >=HP[sites[r.target]] for r in extra),'条')
    results = []
    for i,label in enumerate(LANES):
        road = Corridor(m,i,cls)
        one,ten = (next(road.assault(k)) for k in (1,10))
        chain = list(road.assault(30,waves=3))
        cautious = next(road.assault(10,GroundModel(hold=True)))
        delayed = next(road.assault(30,GroundModel(cannon_range=10,turn=120,splash=False)))
        static = next(road.assault(30,GroundModel(guards=False)))
        for scenario,wave in [('单车',one),('10 辆',ten),('停车点射 10 辆',cautious),
                              ('无守军 30 辆',static),('慢炮无溅射 30 辆',delayed),
                              *[(f'30 辆第{j+1}波',w) for j,w in enumerate(chain)]]:
            print(label,scenario,'存活',wave.remaining,'最近距核电',wave.closest,
                  '摧毁',dict(wave.destroyed),'首次接战帧与路点',wave.first)
        local = [p for p in guns if lane(m,p)==i]
        after = ranking(raids(m,sites,sizes=(8,),lost=ten.lost,targets=local),0)
        combined = sum(n>=5 for p,n in after.items() if p not in ten.lost)
        print(label,'10 辆光棱后，8 架可再拆的完整炮位',combined)
        results.append((one,ten,chain,combined))
    return stats,results


def main():
    import argparse
    from .pipeline import verify_published
    from .registry import bay_keys, lookup
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stress',action='store_true',help='复核两组航线、编队间距、地面削弱与供电损失')
    parser.add_argument('--chart',action='store_true',help='write 集群推演.png beside the map')
    parser.add_argument('--variant',choices=bay_keys(),default='rich-start')
    args = parser.parse_args()
    spec = lookup(1,args.variant)
    print('Published map',spec.key)
    m,_,_ = verify_published(spec)
    stats,results = review(m,spec.cls)
    if args.stress:
        samples,peaks = stress_front(m,{
            '十辆光棱后':[ten.lost for _,ten,_,_ in results],
            '三十辆光棱后':[chain[0].lost for _,_,chain,_ in results],
        })
        stats['tight16'] = losses(m,peaks['十六机同时进入'])
        stats['stress'] = {label:sum(n>0 for n in hits.values()) for label,hits in peaks.items()}
        stats['stress_samples'] = samples
        print(f'两组航线共 {samples} 个目标与航线组合，逐炮独立测试。')
        for label,hits in peaks.items():
            print(label,'受测炮位',len(hits),'可命中',sum(n>0 for n in hits.values()),
                  '可一轮拆除',losses(m,hits),'可投弹架数峰值',max(hits.values(),default=0))
    if args.chart:
        from .rendering.combat import combat_chart
        combat_chart(m,stats,results,spec.cls).save(spec.out/'集群推演.png')


if __name__=='__main__':
    main()
