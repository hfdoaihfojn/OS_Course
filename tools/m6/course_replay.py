"""Build the offline classroom exhibit from the public K90 experiment archives."""
import argparse
import json
from html import escape
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

from compare_e2 import compare as compare_processes
from compare_e5 import compare as compare_queues
from queue_replay import compare_backlog

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/m6"
PAGE = ROOT / "app/src/main/assets/course/replay.html"


def read(path):
    return json.loads(path.read_bytes())


def table(columns, rows):
    heads = "".join(f'<th scope="col">{escape(c)}</th>' for c in columns)
    body = []
    for label, *values in rows:
        cells = "".join(f"<td>{escape(str(v))}</td>" for v in values)
        body.append(f'<tr><th scope="row">{escape(label)}</th>{cells}</tr>')
    return f"<table><thead><tr>{heads}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def panel(name, topic, body):
    return (f'<details class="panel"><summary><strong>{name}</strong><small>{topic}</small></summary>'
            f'<div class="body">{body}</div></details>')


def milestones(witness, records):
    selected = [r for r in records if r.get("request") == witness["request"] and r.get("session") == witness["session"]]
    events = {r["state"]: r for r in selected}
    if len(events) != len(selected):
        raise ValueError("Repeated event in the selected request")
    offer, ui = events["CAMERA_OFFER"], events["UI_APPLIED"]
    if any(offer[k] != ui[k] for k in ("camera_session", "epoch", "frame", "sensor_ns")):
        raise ValueError("UI result belongs to another camera frame")
    for name in ("DISPATCH", "SENT", "REMOTE_ACCEPTED", "REMOTE_RUN_START", "REMOTE_RESULT", "UI_APPLIED"):
        if events[name]["generation"] != witness["generation"] or events[name]["slot"] != ui["slot"]:
            raise ValueError("Mismatched shared slot or generation")
    if (events["REMOTE_RESULT"]["remote_tid"] != witness["worker_tid"]
            or events["REMOTE_ACCEPTED"]["remote_tid"] != witness["receiver_tid"]
            or events["SENT"]["tid"] != witness["sender_tid"]):
        raise ValueError("Mismatched worker or Binder endpoint")
    expected = [
        ("分析回调", offer["callback_ns"]), ("进入队列", events["QUEUED"]["ns"]),
        ("取得执行位置", events["DISPATCH"]["ns"]), ("发送 Binder 请求", events["SENT"]["sent_ns"]),
        ("服务接纳", events["REMOTE_ACCEPTED"]["remote_ns"]), ("工作线程开始", events["REMOTE_RUN_START"]["remote_ns"]),
        ("服务发出结果", events["REMOTE_RESULT"]["remote_ns"]), ("主进程收到结果", events["REMOTE_RESULT"]["ns"]),
        ("主线程应用结果", ui["ns"])]
    times = [v for _, v in expected]
    if (times != sorted(times) or times[1:3] != witness["queue_ns"] or times[3:5] != [witness["sent_ns"], witness["accepted_ns"]]
            or times[5:7] != witness["worker_ns"] or times[-1] != witness["ui_ns"]
            or ui["pid"] != witness["main_pid"] or events["REMOTE_RUN_START"]["remote_pid"] != witness["service_pid"]
            or events["REMOTE_RUN_START"]["remote_tid"] != witness["worker_tid"]):
        raise ValueError("Application events and scheduler witness disagree")
    return [(label, (t-times[0])/1e6) for label,t in expected]


def io_panel():
    run = EVIDENCE / "e0-e6-fixed-v3/run-06"
    w = read(run / "request-witness.json")
    with (run / "events.jsonl").open(encoding="utf-8") as stream:
        points = milestones(w, map(json.loads, stream))
    body = (f'<p>墙面前摄 · 主进程 {w["main_pid"]} · 推理服务 {w["service_pid"]} · 工作线程 {w["worker_tid"]}</p>'
            '<ol class="timeline">' + "".join(f"<li><span>{name}</span><b>{ms:.3f} ms</b></li>" for name,ms in points) + "</ol>")
    sched = w["summary"]
    start, end = w["worker_ns"]
    scheduled = sum(max(0, min(end, stop)-max(start, begin)) for begin,stop,_ in w["worker_slices"])
    if scheduled/1e6 != sched["worker_scheduled_ms"] or (end-start)/1e6 != sched["worker_wall_ms"]:
        raise ValueError("CPU slices disagree with the trace summary")
    body += (f'<p>请求在应用队列等待 <b>{points[2][1]-points[1][1]:.3f} ms</b>。工作线程开始后到发出结果共 '
             f'{sched["worker_wall_ms"]:.3f} ms，Perfetto 记录其中 {sched["worker_scheduled_ms"]:.3f} ms 在 CPU 上运行。</p>'
             '<p class="note">摄像头事件由驱动、Camera HAL 和系统相机服务向上传递。计时起点为 CameraX 分析回调，终点为主线程应用结果。硬件中断和屏幕发光时刻均未采样。</p>')
    return panel("一帧怎样到达界面", "I/O 与调度 · 请求 71", body)


def process_panel(data):
    sections = []
    for key,title in (("combined","固定合成三模型"),("wall","墙面前摄检测")):
        group = data[key]
        rows = []
        for arm,label in (("local","单进程"),("remote","双进程")):
            m = group["means"][arm]
            rows.append((label, sum(x["ui_n"] for x in group[arm]), f'{m["e2e_ms"]:.2f}',
                         f'{m["p95_ms"]:.2f}', f'{m["pss_mib"]:.1f}'))
        remote = group["means"]["remote"]
        sections.append(f"<h3>{title}</h3>" + table(["执行位置","结果数","平均 ms","P95 ms","PSS MiB"],rows)
            + f'<p>双进程发送至接纳 {remote["submit_to_accept"]:.3f} ms，结果回传 {remote["callback_delivery"]:.3f} ms。</p>')
    sections.append('<p class="note">共八轮。每条件两个 5 秒窗口，均值和 P95 分别按两轮等权。延迟从相机回调到界面应用；PSS 按近同时采样合计。短窗不能确定哪种配置普遍更快。</p>')
    return panel("模型放在哪个进程", "Binder · 单双进程对照", "".join(sections))


def queue_panel(groups, backlog):
    sections = []
    for key,title in (("combined","固定合成三模型"),("wall","墙面前摄检测")):
        selected = [g for g in groups if g["source"] == key]
        maximum = max(g["means"]["queue_ms"] for g in selected)
        sections.append(f"<h3>{title}</h3><p>平均排队时间（ms）</p>")
        rows = []
        for g in selected:
            label = f'Q{g["queue"]} 丢' + {"old":"旧","new":"新"}[g["policy"]]
            m, t = g["means"], g["totals"]
            sections.append(f'<div class="bar"><span>{label}</span><i><em style="width:{100*m["queue_ms"]/maximum:.3f}%"></em></i><b>{m["queue_ms"]:.2f}</b></div>')
            rows.append((label, f'{t["dropped_n"]}/{t["offer_n"]}', f'{m["age_p95_ms"]:.1f}', f'{m["ui_fps"]:.2f}'))
        sections.append(table(["队列","丢弃／生产","帧龄 P95 ms","结果/秒"],rows))
    sections.append('<p class="note">Q 是等待队列容量，在途执行上限为 1。每条件两个 5 秒窗口。帧龄是回调到界面应用的耗时，P95 按轮等权。横条在各自场景内以最长排队时间为尺度。</p>')
    sections.append("<h3>若每一帧都留下</h3><p>电脑按同一批入队时刻和分派机会重放两个规则：全部按先后次序保留，或只保留最新一帧等待。每个 5 秒窗口都从空队列开始。</p>")
    for source, title in (("combined", "固定合成三模型"), ("wall", "墙面前摄检测")):
        rows = []
        for key, label in (("fifo", "全部保留"), ("latest", "只留最新")):
            rounds = backlog[source, key]
            rows.append((label, sum(r["dispatched"] for r in rounds),
                         f'{mean(r["pending"] for r in rounds):.1f}', f'{mean(r["p95_ms"] for r in rounds):.1f}'))
        sections.append(f"<h3>{title} · 桌面回放</h3>" +
                        table(["规则", "已分派帧", "窗末积压¹", "等待 P95 ms¹"], rows))
    sections.append('<p class="note">¹ 每种负载六轮等权，分派数为六轮合计。等待时间从入队到分派，只统计已分派帧；窗末仍在排队的另列。分派时刻取自原手机实验，两条规则共用。本表不能测出改变策略后的手机吞吐、内存或卡顿。</p>')
    return panel("丢旧帧还是丢新帧", "背压 · 真机策略与桌面积压对照", "".join(sections))


def field_outcomes(data, pad_audit):
    groups = {g["scene"]: g for g in data["groups"]}
    rows = []
    for scene, label, event, outcome in (
        ("SELF", "本人", "曾匹配", "ever_matched"),
        ("UNKNOWN", "未注册者", "曾判未知", "ever_unknown"),
        ("SCREEN", "屏幕照片", "曾判疑似攻击", "ever_attack"),
    ):
        group = groups[scene]
        windows = group["complete_attempts"]
        counts = [group[arm]["attempt_outcomes"][outcome] for arm in ("off", "on")]
        rows.append((label, event, *(f"{count}/{windows}" for count in counts)))
    audit = next(a for a in pad_audit if a["scene"] == "SCREEN" and a["arm"] == "off"
                 and a["template_version"] == groups["SCREEN"]["template_version"])
    return ("<h3>同帧现场：检测、身份与活体</h3>"
            + table(["场景", "15 秒内的事件", "关闭", "开启"], rows)
            + f'<p>本次共 {sum(g["frames"] for g in groups.values())} 对帧。'
              f'两侧检出人数分歧 {sum(g["known_face_counts"]["different"] for g in groups.values())} 对，'
              f'最终状态分歧 {sum(g["state_disagreements"] for g in groups.values())} 对。</p>'
            + f'<p>屏幕照片有 {audit["undecided_windows"]} 次全窗未形成稳定判定。'
              f'其中有 {audit["undecided_attack_frames"]} 帧落入攻击分数区间，未凑足满足时间条件的连续三帧。'
              '这次应记为无稳定判定。照片的三次尝试均未接受为注册身份。</p>'
              '<p class="note">一名注册者、一名未注册者和所测屏幕照片。图优化仅切换 SCRFD；'
              '检测比较只统计人数。打印照片另有课堂手测。</p>')


def graph_panel(data, field, pad_audit):
    sections = []
    for metric,title in (("load_ms","创建 SCRFD 会话"),("run_ms","固定输入单次推理")):
        rows = []
        for key,label in (("NO_OPT","关闭"),("ALL_OPT","开启")):
            m = data["arms"][key][metric]
            rows.append((label,m["n"],*(f'{m[k]:.2f}' for k in ("mean","p50","p95"))))
        sections.append(f"<h3>{title}</h3>" + table(["图优化","样本数","平均 ms","P50 ms","P95 ms"],rows))
    sections.append('<p class="note">两组使用同一份 SCRFD 权重和三种固定输入。每轮新建会话，预热后计时。'
                    '八轮按相邻轮配对，平均推理差主要来自第 5–6 轮。这里展示模型性能。</p>')
    sections.append(field_outcomes(field, pad_audit))
    return panel("图优化改变了什么", "SCRFD · 八轮计时与三组现场同帧", "".join(sections))


def render():
    e2, e5 = EVIDENCE/"e2-k90-v1", EVIDENCE/"e5-k90-v1"
    processes, queues = compare_processes(e2), compare_queues(e5)
    if processes != read(e2/"comparison.json") or queues != read(e5/"comparison.json"):
        raise ValueError("Recomputed comparisons differ from the archived results")
    field = EVIDENCE / "e1-field-k90"
    graph = graph_panel(read(EVIDENCE/"e1-graph-performance/comparison.json"),
                        read(field/"field-aggregates-3groups.json"), read(field/"pad-audit-3groups.json"))
    sections = [io_panel(), process_panel(processes), queue_panel(queues, compare_backlog(e5)), graph]
    shell = Path(__file__).with_name("course_replay.template.html").read_text(encoding="utf-8")
    from xml.etree import ElementTree
    values = ROOT / "app/src/main/res/values"
    colors = {e.get("name"): e.text for e in ElementTree.parse(values / "classroom_colors.xml").getroot()}
    roles = {"bg":"canvas", "paper":"card", "ink":"ink", "sub":"secondary", "line":"line", "tint":"accent", "track":"accent_soft"}
    css = ";".join(f"--{key}:{colors['classroom_'+role]}" for key, role in roles.items())
    radius = ElementTree.parse(values / "design_tokens.xml").find("dimen[@name='lab_card_radius']").text
    shell = shell.replace("/* design tokens */", css + ";--card-radius:" + radius.replace("dp","px"))
    return shell.replace("<!-- experiments -->", "\n".join(sections))


def check_apk(apk, expected):
    entry = "assets/course/replay.html"
    with ZipFile(apk) as archive:
        if archive.namelist().count(entry) != 1 or archive.read(entry) != expected:
            raise ValueError("APK missing the verified classroom exhibit or contains different content")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true", help="verify the packaged page without changing it")
    cli.add_argument("--apk", type=Path, help="also verify the actual APK entry, without modifying the page")
    args = cli.parse_args()
    expected = render()
    if args.check or args.apk:
        if PAGE.read_text(encoding="utf-8") != expected:
            raise SystemExit("Packaged page differs from the archived evidence")
        if args.apk:
            check_apk(args.apk, PAGE.read_bytes())
    else:
        PAGE.parent.mkdir(parents=True, exist_ok=True)
        PAGE.write_text(expected, encoding="utf-8", newline="\n")
