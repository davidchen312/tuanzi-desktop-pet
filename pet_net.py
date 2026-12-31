# -*- coding: utf-8 -*-
"""
=============================================================
  团子桌宠 v1.5 · 串门功能共享模块（Windows / macOS 通用）
=============================================================
  UDP 广播发现局域网里的其他团子；TCP 完成「串门」会话：
    - 访客发起 VISIT，主人接受后在自家桌面上渲染一只「客猫」陪玩
    - 到时间或访客主动回家时结束，访客的原身返回自家桌面
  协议为换行分隔的 JSON 行，全部限定在局域网内使用（玩具级，无鉴权）。

  NetManager 通过回调把事件抛给平台层（线程安全：回调里只做轻量操作，
  平台层再把状态转交给自己的主循环消化）。
"""

import json
import os
import random
import socket
import threading
import time

APP_TAG = "DeskCatPet"
NETDEBUG = bool(os.environ.get("DESKCAT_NETDEBUG"))

try:
    import paho.mqtt.client as mqtt  # 可选依赖：跨城市串门用
    HAS_MQTT = True
except Exception:
    mqtt = None
    HAS_MQTT = False


def _dbg(*a):
    if NETDEBUG:
        print("[net]", *a, flush=True)


def local_ips():
    """本机所有局域网 IPv4 地址。"""
    ips = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None,
                                       socket.AF_INET):
            ip = info[4][0]
            if ip not in ips and not ip.startswith("127."):
                ips.append(ip)
    except Exception:
        pass
    try:  # 兜底：连一个外部地址拿到出口 IP（不实际发包）
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip not in ips and not ip.startswith("127."):
            ips.append(ip)
    except Exception:
        pass
    return ips


def broadcast_targets():
    targets = {"255.255.255.255"}
    for ip in local_ips():
        parts = ip.split(".")
        parts[-1] = "255"
        targets.add(".".join(parts))
    return targets


# =============================================================
#  跨城市串门：公共 MQTT 中继 + 串门暗号
#  双方填同一个暗号 → 同一主题下互相发现、互发拜访状态。
#  只传「来玩啦/回家」这类控制消息，动画全部本地渲染。
# =============================================================
def _room_topic(room):
    return "deskcat/room/%s" % (room or "")


class MqttLink:
    """封装 paho-mqtt：连接 / 心跳 hello / 遗嘱 / 消息分发。

    回调都在 paho 的后台线程里触发，平台层自行转交主线程。
    """

    def __init__(self, broker, port, room, pet_id, name, color,
                 on_peer=None, on_msg=None, on_status=None,
                 on_game_msg=None):
        self.broker = broker
        self.port = port
        self.room = room
        self.pet_id = pet_id
        self.name = name
        self.color = color
        self.on_peer = on_peer            # fn(peer_dict)
        self.on_msg = on_msg              # fn(msg_dict)
        self.on_status = on_status        # fn("online"|"offline")
        self.on_game_msg = on_game_msg    # v1.10.0：fn(msg_dict) 游戏广播
        self.client = None
        self._stop = threading.Event()
        self._hello_t = None
        self._conn_ok = False

    def start(self):
        if not HAS_MQTT:
            if self.on_status:
                self.on_status("offline")
            return
        try:
            self.client = mqtt.Client(
                client_id="deskcat-%s" % self.pet_id, clean_session=True)
            self.client.on_connect = self._on_connect
            self.client.on_message = self._on_message
            self.client.on_disconnect = self._on_disconnect
            # 遗嘱：异常掉线时自动告诉房间里的好友「我走了」
            self.client.will_set(_room_topic(self.room),
                                 json.dumps({"t": "gone", "id": self.pet_id}))
            # v1.6.1：用 connect_async，避免慢网络下 connect() 阻塞 UI 线程
            self.client.connect_async(self.broker, self.port, keepalive=30)
            self.client.loop_start()
            self._hello_t = threading.Thread(target=self._hello_loop,
                                             daemon=True)
            self._hello_t.start()
        except Exception as e:
            _dbg("mqtt start failed:", e)
            if self.on_status:
                self.on_status("offline")

    def stop(self):
        self._stop.set()
        try:
            if self.client:
                self.client.publish(_room_topic(self.room),
                                    json.dumps({"t": "gone", "id": self.pet_id}))
        except Exception:
            pass
        # v1.6.4：先 disconnect（清空待发队列），再停网络循环
        try:
            if self.client:
                self.client.disconnect()
        except Exception:
            pass
        try:
            if self.client:
                self.client.loop_stop()
        except Exception:
            pass
        self.client = None

    def send(self, msg):
        if self.client:
            try:
                self.client.publish(_room_topic(self.room),
                                    json.dumps(msg, ensure_ascii=False))
            except Exception:
                pass

    def _hello_loop(self):
        while not self._stop.is_set():
            if self.client and self._conn_ok:
                self.send({"t": "hello", "id": self.pet_id,
                           "name": self.name, "color": list(self.color)})
            self._stop.wait(6.0)

    def _on_connect(self, client, userdata, flags, rc, *a):
        if self._stop.is_set() or self.client is None:
            return
        if rc == 0:
            self._conn_ok = True
            self.client.subscribe(_room_topic(self.room))
            self.send({"t": "hello", "id": self.pet_id,
                       "name": self.name, "color": list(self.color)})
            if self.on_status:
                self.on_status("online")
        else:
            self._conn_ok = False
            if self.on_status:
                self.on_status("offline")

    def _on_disconnect(self, *a):
        if self._stop.is_set() or self.client is None:
            return
        self._conn_ok = False
        if self.on_status:
            self.on_status("offline")

    def _on_message(self, client, userdata, msg):
        try:
            m = json.loads(msg.payload.decode("utf-8", "replace"))
        except Exception:
            return
        if not isinstance(m, dict):
            return
        if m.get("t") == "hello" and m.get("id") != self.pet_id:
            if self.on_peer:
                try:
                    self.on_peer({
                        "host": str(m.get("name", "好友")),
                        "name": str(m.get("name", "团子")),
                        "color": tuple(m.get("color", [255, 150, 90])),
                        "ip": "暗号房间", "tcp": 0,
                        "mqtt": True, "mqtt_id": str(m.get("id", "")),
                        "seen": time.time(),
                    })
                except Exception:
                    pass
            return
        if m.get("t") == "gone":
            if self.on_msg:
                try:
                    self.on_msg({"t": "gone", "id": str(m.get("id", ""))})
                except Exception:
                    pass
            return
        # v1.10.0：房间小游戏消息是广播的（没有 to），直接透传
        if str(m.get("t", "")).startswith("game_"):
            if self.on_game_msg:
                try:
                    self.on_game_msg(m)
                except Exception:
                    pass
            return
        # 控制消息：只处理发给自己的
        if m.get("to") == self.pet_id and self.on_msg:
            try:
                self.on_msg(m)
            except Exception:
                pass


class NetManager:
    """串门网络层。所有回调都在后台线程里触发，平台层自行转交主线程。"""

    def __init__(self, udp_port=45678, tcp_port=45679, allow=True,
                 announce_interval=3.0, peer_ttl=12.0, visit_seconds=60.0,
                 loopback=False, color=(255, 150, 90), pet_id=None):
        self.udp_port = udp_port
        self.tcp_port = tcp_port
        self.allow = allow
        self.announce_interval = announce_interval
        self.peer_ttl = peer_ttl
        self.visit_seconds = visit_seconds
        self.loopback = loopback
        self.color = color
        self.host_name = socket.gethostname()

        # 回调（后台线程里调用）
        self.on_peers_changed = None       # fn(peer_list)
        self.on_guest_in = None            # fn(name, color, ip, uid) 客猫来了
        self.on_guest_left = None          # fn() 客猫离开
        self.on_travel_result = None       # fn(ok, why) 串门是否成功
        self.on_host_bye = None            # fn() 主人家发来 bye
        self.on_status_changed = None      # v1.6：fn(status) 暗号房间连接状态
        self.on_net_error = None           # v1.6.4：fn(msg) 端口被占等网络错误
        # v1.10.0：房间小游戏消息（广播给房间内所有人）
        self.on_game_msg = None            # fn(msg_dict)

        self.peers = {}                    # ip -> {host, name, color, seen}
        self._guest = None                 # 主人端：{name, color, ip, sock, via}
        self._travel_sock = None           # 访客端：当前连接（TCP）
        self._travel_via = None            # "tcp" / "mqtt"
        self._travel_peer = None           # MQTT 访客端：对方 pet_id
        self._stop = threading.Event()
        self._threads = []
        self._lock = threading.Lock()
        # v1.6.4：UDP 广播自排除用实例 uid（不能用 tcp 端口：不同机器默认端口相同）
        # v1.13.0：pet_id 由平台层持久化提供 —— 跨设备记忆靠它认人。
        # 缺省回退到旧的随机 uid（向后兼容：不传 pet_id 的老调用仍可用）。
        self.uid = str(pet_id or "") or ("%s-%d-%04d" % (
            socket.gethostname()[:10], os.getpid(), random.randint(0, 9999)))

        # —— v1.6：跨城市串门（MQTT 中继）——
        self.mqtt = None
        self.mqtt_room = ""
        self.mqtt_status = "off"           # off / online / offline
        self._mqtt_peers = {}              # v1.6.4：房间好友字典 mqtt_id -> peer
        self._mqtt_guest_deadline = 0.0
        self._mqtt_guest_timer = None
        self._mqtt_welcome_timer = None
        # v1.6.4：会话 nonce + 状态标志，修复定时器竞争与跨会话误匹配
        self._mqtt_nonce = None
        self._mqtt_awaiting_welcome = False
        self._mqtt_awaiting_bye = False

    # ---------------- 生命周期 ----------------
    def start(self):
        for target in (self._udp_loop, self._tcp_loop):
            t = threading.Thread(target=target, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self):
        self._stop.set()
        try:
            if self._travel_sock:
                self._travel_sock.close()
        except Exception:
            pass
        self.stop_mqtt()

    # ---------------- 跨城市串门（MQTT） ----------------
    def start_mqtt(self, room, broker="broker.emqx.io", port=1883):
        """加入暗号房间。room 为空则退出。"""
        # v1.6.4：过滤 MQTT 主题保留字符（/ # +），防主题注入
        room = "".join(ch for ch in (room or "").strip().upper()
                       if ch.isalnum() or ch in "-_")[:12]
        if not room:
            self.stop_mqtt()
            return False
        if not HAS_MQTT:
            return False
        if self.mqtt is not None and self.mqtt.room == room \
                and self.mqtt.broker == broker:
            return True
        self.stop_mqtt()
        self.mqtt_room = room
        self._mqtt_peers = {}
        self.mqtt_status = "online"
        self.mqtt = MqttLink(
            broker, port, room,
            # v1.13.0：用稳定 uid 做 pet_id —— 跨设备记忆才能认对「谁是谁」。
            pet_id=self.uid,
            name=self.host_name, color=self.color,
            on_peer=self._on_mqtt_peer, on_msg=self._on_mqtt_msg,
            on_status=self._on_mqtt_status,
            on_game_msg=self._on_game_msg)
        self.mqtt.start()
        return True

    def stop_mqtt(self):
        # v1.6.4：退出房间时清掉旅行状态与悬挂定时器，避免幽灵回调。
        # 先把 self.mqtt 摘空，disconnect 触发的 offline 回调就不会再提示。
        mq = self.mqtt
        self.mqtt = None
        self._cancel_timer(self._mqtt_welcome_timer)
        self._cancel_timer(self._mqtt_guest_timer)
        self._travel_via = None
        self._travel_peer = None
        self._mqtt_nonce = None
        self._mqtt_awaiting_welcome = False
        self._mqtt_awaiting_bye = False
        if mq:
            mq.stop()
        self.mqtt_room = ""
        self.mqtt_status = "off"
        self._mqtt_peers = {}

    def mqtt_peer(self):
        """暗号房间里最新现身的好友（调试钩子/自动测试用）。"""
        best = None
        now = time.time()
        for p in self._mqtt_peers.values():
            if now - p.get("seen", 0) <= self.peer_ttl * 3 \
                    and (best is None or p.get("seen", 0) > best.get("seen", 0)):
                best = p
        return best

    def visit_mqtt(self, peer_id):
        """访客端：通过暗号房间去好友家串门。"""
        if not self.mqtt or not peer_id:
            return
        if peer_id == self.mqtt.pet_id:      # 别串自己家门
            return
        # v1.6.4：会话 nonce + 状态标志
        self._mqtt_nonce = "%06d" % random.randint(0, 999999)
        self._mqtt_awaiting_welcome = True
        self._mqtt_awaiting_bye = False
        self._travel_via = "mqtt"
        self._travel_peer = peer_id
        self.mqtt.send({"t": "visit", "id": self.mqtt.pet_id,
                        "to": peer_id, "name": self.host_name,
                        "color": list(self.color),
                        "nonce": self._mqtt_nonce})
        # 6 秒内没收到 welcome 就判定失败
        self._cancel_timer(self._mqtt_welcome_timer)
        self._mqtt_welcome_timer = threading.Timer(
            6.0, self._mqtt_welcome_timeout)
        self._mqtt_welcome_timer.start()

    def _mqtt_travel_cleanup(self):
        self._travel_peer = None
        self._mqtt_nonce = None
        self._mqtt_awaiting_bye = False
        self._mqtt_awaiting_welcome = False

    def _mqtt_welcome_timeout(self):
        # v1.6.4：只有仍在等 welcome 才判定失败（cancel 竞争防护）
        if self._mqtt_awaiting_welcome and self._travel_via == "mqtt" \
                and self._travel_peer:
            self._mqtt_awaiting_welcome = False
            self._travel_via = None
            self._travel_peer = None
            self._mqtt_nonce = None
            if self.on_travel_result:
                try:
                    self.on_travel_result(False, "对方没回应（可能不在家）")
                except Exception:
                    pass

    @staticmethod
    def _cancel_timer(t):
        if t:
            try:
                t.cancel()
            except Exception:
                pass

    def _on_mqtt_status(self, status):
        self.mqtt_status = "online" if status == "online" else "offline"
        if self.on_status_changed:
            try:
                self.on_status_changed(self.mqtt_status)
            except Exception:
                pass

    def _on_game_msg(self, m):
        """v1.10.0：房间内小游戏广播消息，交给平台层处理。"""
        if self.on_game_msg:
            try:
                self.on_game_msg(m)
            except Exception:
                pass

    def send_game(self, msg: dict) -> bool:
        """v1.10.0：往暗号房间广播一条游戏消息。"""
        if not self.mqtt:
            return False
        try:
            self.mqtt.send(msg)
            return True
        except Exception:
            return False

    def _on_mqtt_peer(self, peer):
        # v1.6.4：多实例房间用字典，不再互相顶掉
        pid = peer.get("mqtt_id")
        if pid:
            self._mqtt_peers[pid] = peer
            now = time.time()
            self._mqtt_peers = {k: v for k, v in self._mqtt_peers.items()
                                if now - v.get("seen", 0) <= self.peer_ttl * 3}
            if self.on_peers_changed:
                try:
                    self.on_peers_changed(self.peer_list())
                except Exception:
                    pass

    def _on_mqtt_msg(self, m):
        t = m.get("t")
        _dbg("mqtt msg:", m)
        if t == "gone":
            # v1.6.4：好友下线：清好友列表；若我正串它家 → 按会话结束处理
            gid = str(m.get("id", ""))
            if gid in self._mqtt_peers:
                del self._mqtt_peers[gid]
                if self.on_peers_changed:
                    try:
                        self.on_peers_changed(self.peer_list())
                    except Exception:
                        pass
            if self._travel_via == "mqtt" and self._travel_peer == gid:
                self._cancel_timer(self._mqtt_welcome_timer)
                self._travel_via = None
                self._travel_peer = None
                self._mqtt_nonce = None
                self._mqtt_awaiting_welcome = False
                self._mqtt_awaiting_bye = False
                if self.on_host_bye:
                    try:
                        self.on_host_bye()
                    except Exception:
                        pass
            return
        if t == "visit":
            # 主人端：接待暗号房间里的访客
            mq = self.mqtt
            if not mq:
                return
            with self._lock:
                if not self.allow or self._guest is not None:
                    mq.send({"t": "refuse", "id": mq.pet_id,
                             "to": m.get("id"),
                             "nonce": str(m.get("nonce", "")),
                             "why": "closed" if not self.allow else "busy"})
                    return
                self._guest = {"name": str(m.get("name", "团子")),
                               "color": tuple(m.get("color", [255, 150, 90])),
                               "ip": "暗号房间", "sock": None, "via": "mqtt",
                               "peer_id": str(m.get("id", "")),
                               "nonce": str(m.get("nonce", ""))}
                g = self._guest
            mq.send({"t": "welcome", "id": mq.pet_id,
                     "to": m.get("id"), "nonce": g["nonce"]})
            if self.on_guest_in:
                try:
                    self.on_guest_in(g["name"], g["color"], "暗号房间")
                except Exception:
                    pass
            self._schedule_mqtt_guest_end()
        elif t == "welcome":
            if (self._travel_via == "mqtt" and self._travel_peer == m.get("id")
                    and m.get("nonce") == self._mqtt_nonce):
                self._cancel_timer(self._mqtt_welcome_timer)
                self._mqtt_awaiting_welcome = False
                self._mqtt_awaiting_bye = True   # 等主人结束会话的 bye
                if self.on_travel_result:
                    try:
                        self.on_travel_result(True, "")
                    except Exception:
                        pass
        elif t == "refuse":
            if (self._travel_via == "mqtt" and self._travel_peer == m.get("id")
                    and m.get("nonce") == self._mqtt_nonce):
                self._cancel_timer(self._mqtt_welcome_timer)
                self._mqtt_awaiting_welcome = False
                self._travel_via = None
                self._travel_peer = None
                self._mqtt_nonce = None
                why = {"busy": "它家已经有客人啦",
                       "closed": "它家没开门（未允许串门）"}.get(
                    m.get("why", ""), "它家没开门")
                if self.on_travel_result:
                    try:
                        self.on_travel_result(False, why)
                    except Exception:
                        pass
        elif t == "leave":
            # 主人端：访客主动回家（nonce 匹配才认，防旧会话误杀新会话）
            with self._lock:
                g = self._guest
            if g and g.get("via") == "mqtt" \
                    and g.get("peer_id") == m.get("id") \
                    and (not g.get("nonce") or g.get("nonce") == m.get("nonce")):
                self._mqtt_end_guest()
        elif t == "bye":
            # v1.6.4：nonce 匹配才认；兼容旧版无 nonce 的 bye（等 bye 状态下）
            if self._travel_peer == m.get("id") and (
                    (m.get("nonce") and m.get("nonce") == self._mqtt_nonce)
                    or (not m.get("nonce") and self._mqtt_awaiting_bye)):
                self._cancel_timer(self._mqtt_welcome_timer)
                self._travel_via = None
                self._travel_peer = None
                self._mqtt_nonce = None
                self._mqtt_awaiting_bye = False
                self._mqtt_awaiting_welcome = False
                if self.on_host_bye:
                    try:
                        self.on_host_bye()
                    except Exception:
                        pass

    def _schedule_mqtt_guest_end(self):
        self._cancel_timer(self._mqtt_guest_timer)
        self._mqtt_guest_deadline = time.time() + self.visit_seconds
        self._mqtt_guest_timer = threading.Timer(
            self.visit_seconds, self._mqtt_end_guest)
        self._mqtt_guest_timer.start()

    def _mqtt_end_guest(self):
        with self._lock:
            g, self._guest = self._guest, None
        if not g:
            return
        if self.mqtt:
            self.mqtt.send({"t": "bye", "id": self.mqtt.pet_id,
                            "to": g.get("peer_id"),
                            "nonce": g.get("nonce", "")})
        if self.on_guest_left:
            try:
                self.on_guest_left()
            except Exception:
                pass

    # ---------------- 对平台层的接口 ----------------
    def peer_list(self):
        now = time.time()
        with self._lock:
            out = [p for ip, p in self.peers.items()
                   if now - p.get("seen", 0) <= self.peer_ttl]
        # v1.6.4：合并暗号房间里所有在线好友
        for p in list(self._mqtt_peers.values()):
            if now - p.get("seen", 0) <= self.peer_ttl * 3 and p not in out:
                out.append(p)
        out.sort(key=lambda p: p.get("host", ""))
        return out

    def set_allow(self, allow):
        self.allow = allow

    def visit(self, ip, port=None):
        """访客端：去 ip 家串门。port 缺省时用发现列表里的端口。"""
        if port is None:
            with self._lock:
                port = int(self.peers.get(ip, {}).get("tcp", self.tcp_port))
        self._travel_via = "tcp"
        t = threading.Thread(target=self._visit_worker, args=(ip, port), daemon=True)
        t.start()

    def return_home(self):
        """访客端：提前回家。发 leave 后等主人回 bye（4 秒兜底清理）。"""
        if self._travel_via == "mqtt" and self.mqtt and self._travel_peer:
            self.mqtt.send({"t": "leave", "id": self.mqtt.pet_id,
                            "to": self._travel_peer,
                            "nonce": self._mqtt_nonce})
            self._travel_via = None
            self._mqtt_awaiting_welcome = False
            self._mqtt_awaiting_bye = True
            # 保留 _travel_peer/nonce 等 bye 回来，4 秒后兜底清掉
            self._cancel_timer(self._mqtt_welcome_timer)
            self._mqtt_welcome_timer = threading.Timer(
                4.0, self._mqtt_travel_cleanup)
            self._mqtt_welcome_timer.start()
            return
        sock = self._travel_sock
        if not sock:
            return
        try:
            sock.sendall((json.dumps({"t": "leave"}) + "\n").encode("utf-8"))
        except Exception:
            pass
        _dbg("visitor: leave sent")

        def _force_close(s):
            if s is self._travel_sock:
                self._travel_sock = None
                try:
                    s.close()
                except Exception:
                    pass

        threading.Timer(4.0, _force_close, args=(sock,)).start()

    def send_guest_away(self):
        """主人端：送客。"""
        g = self._guest
        if g:
            if g.get("via") == "mqtt":
                self._mqtt_end_guest()
                return
            try:
                g["sock"].sendall((json.dumps({"t": "bye"}) + "\n").encode("utf-8"))
                g["sock"].close()
            except Exception:
                pass
            self._clear_guest()

    # ---------------- UDP 发现 ----------------
    def _announce(self, sock):
        msg = json.dumps({
            "app": APP_TAG, "v": 1,
            "host": self.host_name, "name": "团子",
            "tcp": self.tcp_port, "color": list(self.color),
            "uid": self.uid,
        })
        for ip in broadcast_targets():
            try:
                sock.sendto(msg.encode("utf-8"), (ip, self.udp_port))
            except Exception:
                pass
        if self.loopback:
            try:
                sock.sendto(msg.encode("utf-8"), ("127.0.0.1", self.udp_port))
            except Exception:
                pass

    def _udp_loop(self):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            except Exception:
                pass
            sock.bind(("", self.udp_port))
            sock.settimeout(0.8)
            last_ann = 0.0
            while not self._stop.is_set():
                now = time.time()
                if now - last_ann >= self.announce_interval:
                    last_ann = now
                    self._announce(sock)
                try:
                    data, addr = sock.recvfrom(4096)
                except socket.timeout:
                    continue
                except OSError:
                    break
                try:
                    m = json.loads(data.decode("utf-8", "replace"))
                    if m.get("app") != APP_TAG:
                        continue
                    # v1.6.4：用实例 uid 排除自己发的广播。
                    # 不能用 tcp 端口判据——不同机器默认端口相同会互丢。
                    if m.get("uid") == self.uid:
                        continue
                    if not m.get("uid") and m.get("tcp") == self.tcp_port:
                        continue      # 旧版（无 uid）兼容：同端口视为自己
                    with self._lock:
                        self.peers[addr[0]] = {
                            "host": str(m.get("host", addr[0])),
                            "name": str(m.get("name", "团子")),
                            "color": tuple(m.get("color", [255, 150, 90])),
                            "ip": addr[0], "tcp": int(m.get("tcp", self.tcp_port)),
                            "seen": time.time(),
                        }
                    if self.on_peers_changed:
                        try:
                            self.on_peers_changed(self.peer_list())
                        except Exception:
                            pass
                except Exception:
                    continue
        except Exception as e:
            if self.on_net_error:
                try:
                    self.on_net_error("串门端口被占用（%s）" % str(e)[:40])
                except Exception:
                    pass
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass

    # ---------------- TCP 会话 ----------------
    def _tcp_loop(self):
        srv = None
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("", self.tcp_port))
            srv.listen(2)
            srv.settimeout(0.8)
            while not self._stop.is_set():
                try:
                    conn, addr = srv.accept()
                except socket.timeout:
                    continue
                except OSError:
                    break
                threading.Thread(target=self._host_worker, args=(conn, addr),
                                 daemon=True).start()
        except Exception as e:
            if self.on_net_error:
                try:
                    self.on_net_error("串门端口被占用（%s）" % str(e)[:40])
                except Exception:
                    pass
        finally:
            if srv:
                try:
                    srv.close()
                except Exception:
                    pass

    def _host_worker(self, conn, addr):
        """主人端：接待一位访客。"""
        conn.settimeout(1.0)
        buf = b""
        try:
            while b"\n" not in buf:
                chunk = conn.recv(1024)
                if not chunk:
                    return
                buf += chunk
            line, buf = buf.split(b"\n", 1)
            m = json.loads(line.decode("utf-8", "replace"))
            if m.get("t") != "visit":
                return
            with self._lock:
                if not self.allow or self._guest is not None:
                    why = "closed" if not self.allow else "busy"
                    conn.sendall((json.dumps({"t": "refuse", "why": why}) + "\n")
                                 .encode("utf-8"))
                    conn.close()
                    return
                self._guest = {"name": str(m.get("name", "团子")),
                               "color": tuple(m.get("color", [255, 150, 90])),
                               "ip": addr[0], "sock": conn, "via": "tcp",
                               "uid": str(m.get("uid", "") or "")}
                g = self._guest
            conn.sendall((json.dumps({"t": "welcome"}) + "\n").encode("utf-8"))
            if self.on_guest_in:
                try:
                    self.on_guest_in(g["name"], g["color"], addr[0], g["uid"])
                except Exception:
                    pass
            deadline = time.time() + self.visit_seconds
            got_leave = False
            # v1.6.4：先消费缓冲区里已完整的行，再收新数据
            while time.time() < deadline and not self._stop.is_set() \
                    and not got_leave:
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        msg = json.loads(line.decode("utf-8", "replace"))
                    except Exception:
                        continue
                    if msg.get("t") == "leave":
                        got_leave = True
                        break
                if got_leave:
                    break
                try:
                    chunk = conn.recv(1024)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                buf += chunk
            try:
                conn.sendall((json.dumps({"t": "bye"}) + "\n").encode("utf-8"))
            except Exception:
                pass
            self._clear_guest()
        except Exception:
            self._clear_guest()
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _clear_guest(self):
        with self._lock:
            g, self._guest = self._guest, None
        if g and self.on_guest_left:
            try:
                self.on_guest_left()
            except Exception:
                pass

    def _visit_worker(self, ip, port):
        """访客端：连到主人家串门。"""
        conn = None
        try:
            conn = socket.create_connection((ip, port), timeout=6)
            conn.sendall((json.dumps({
                "t": "visit", "name": self.host_name, "color": list(self.color),
                "uid": self.uid,
            }) + "\n").encode("utf-8"))
            conn.settimeout(6.0)            # v1.6.4：welcome 允许等满 6 秒
            buf = b""
            while b"\n" not in buf:
                chunk = conn.recv(1024)
                if not chunk:
                    raise OSError("连接被关闭")
                buf += chunk
            conn.settimeout(1.0)            # 会话期心跳恢复 1 秒粒度
            line, buf = buf.split(b"\n", 1)   # 剩余字节保留给主循环
            m = json.loads(line.decode("utf-8", "replace"))
            if m.get("t") != "welcome":
                why = {"busy": "它家已经有客人啦", "closed": "它家没开门（未允许串门）"}.get(
                    m.get("why", ""), "它家没开门")
                if self.on_travel_result:
                    self.on_travel_result(False, why)
                conn.close()
                return
            self._travel_sock = conn
            if self.on_travel_result:
                self.on_travel_result(True, "")
            _dbg("visitor: welcome ok, entering read loop")
            got_bye = False
            # v1.6.4：先消费缓冲区已完整的行；EOF/断连按「会话结束」处理，
            # 否则主人崩了访客会永远卡在门外。
            while not self._stop.is_set() and not got_bye:
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    try:
                        msg = json.loads(line.decode("utf-8", "replace"))
                    except Exception:
                        continue
                    _dbg("visitor: msg", msg)
                    if msg.get("t") == "bye":
                        got_bye = True
                        break
                if got_bye:
                    break
                try:
                    chunk = conn.recv(1024)
                except socket.timeout:
                    continue
                except OSError:
                    _dbg("visitor: recv OSError")
                    break
                if not chunk:
                    _dbg("visitor: EOF")
                    break
                buf += chunk
            # TCP 会话结束（收到 bye 或主人掉线断连）都按同一回调处理
            if self._travel_via != "mqtt" and self.on_host_bye:
                try:
                    self.on_host_bye()
                except Exception:
                    pass
        except Exception as e:
            if self.on_travel_result:
                self.on_travel_result(False, "串门失败：%s" % str(e)[:60])
        finally:
            if self._travel_sock is conn:
                self._travel_sock = None
            if self._travel_via == "tcp":
                self._travel_via = None
            if conn:
                try:
                    conn.close()
                except Exception:
                    pass
