import json,sys,statistics
REG={'E28011704000021D49538B98':'clipper1','E28011704000021D495419B7':'clipper2','E2806894000040156B22A597':'mm1','E28068940000401A2C14108B':'mm2','E28011704000021D49523948':'potong1','E28011704000021D4953FD38':'obeng2','E28011704000021D4952A198':'solder1','E28011704000021D4951B199':'skun1','E28011704000021D49532B48':'solder2'}
for f in sys.argv[1:]:
    st=json.load(open(f))['stats']
    w=[st.get(e,{}).get('window_pct',0) for e in REG]; g=[st.get(e,{}).get('longest_gap_s',40) for e in REG]
    weak=sorted(REG, key=lambda e: st.get(e,{}).get('window_pct',0))[:3]
    print(f"{f.split('/')[-1]:14} min {min(w):5.1f} med {statistics.median(w):5.1f} maxgap {max(g):5.2f} weak "+", ".join(f"{REG[e]}:{st.get(e,{}).get('window_pct',0)}/{st.get(e,{}).get('longest_gap_s','-')}" for e in weak)+f" other={len(set(st)-set(REG))}")
