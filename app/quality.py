from pathlib import Path
import json,html

def report(root):
    text="""<style>h2{color:#183c58}h3{color:#146698}th{background:#e6eff6;color:#234965}td{background:#f4f8fb}</style>
    <h2>交付检查　 /　 M2.19</h2><p>参考结果与草案分离。以下为本机最近一次验证记录，当前工程的结果请在全河道窗口查看。</p>"""
    mixed=Path(root)/'artifacts/mixed.json'
    if mixed.is_file():
        data=json.loads(mixed.read_text())
        state='候选未通过' if data['decision']=='reject' else '待复核'
        text+=f'<h3>Mixed Flow　 ·　 {state}</h3><table cellspacing="2" cellpadding="7" width="100%"><tr><th>步数</th><th>算法</th><th>水位最大误差 m</th><th>流量最大误差 m³/s</th><th>退化项</th></tr>'
        for r in data['runs']:
            for name in ('loss213','loss215'):
                a=r[name]['metrics']
                n=len(r['regressions']) if name=='loss215' else '基线'
                text+=f"""<tr><td>{int(r['steps'])}</td><td>{name}</td><td>{a['stage_m']['maximum']:.5f}</td><td>{a['Q_m3s']['maximum']:.5f}</td><td>{n}</td></tr>"""
        text+='</table>'
    trial=Path(root)/'artifacts/mixed219.json'
    if trial.is_file():
        trialdata=json.loads(trial.read_text())
        text+='<h3>调和平均试验　 /　 保留原基线</h3><p>步数与退化项数　'+'　·　'.join(str(r['steps'])+' 步 / '+str(len(r['regressions']))+' 项' for r in trialdata['runs'])+'</p>'
    path=Path(root)/'artifacts/exchange217.json'
    if path.is_file():
        a=json.loads(path.read_text())['ArcGIS']
        text+=f"""<h3>工程交换　 ·　 限定验证范围</h3>
        <p>ArcGIS Desktop {html.escape(a['version'])}　 /　 {int(a['stations'])} 条断面线，{int(a['vertices'])} 个顶点。另测中文值、整数和空值通过，936 警告仍存在。</p>
        <p>HEC-HMS、HEC-RAS　 /　 Castro 与 Muncie 限定样本已由本机原版复算并回迁。</p>"""
    return text+'<p>DSS6 / DSS7　 /　 DSS7 已验证 120 个值及原生质量码、ASCII 备注和试验时区。DSS6 仍需伴随文件。</p>'
