"""
双AI对战平台 - Dual AI Battle Platform
========================================
模式一：辩论模式 —— GLM vs DeepSeek 哲学辩论
模式二：博弈模式 —— 主持人 + 两个AI玩家智斗博弈
"""

import streamlit as st
import openai
import json
import os
import time
import random
import datetime
from pathlib import Path
from typing import List, Dict, Optional

st.set_page_config(page_title="双AI对战", page_icon="🎯", layout="wide",
                   initial_sidebar_state="collapsed")

# ============================================================
# 配置管理
# ============================================================
def load_config() -> dict:
    """
    加载配置，优先级：环境变量 > Streamlit Secrets > config.json。
    本地开发用 config.json，部署到 Streamlit Cloud 用 st.secrets。
    """
    env_map = {
        "deepseek_a":{"api_key": "DEEPSEEK_A_API_KEY", "base_url": "DEEPSEEK_A_BASE_URL", "model": "DEEPSEEK_A_MODEL"},
        "deepseek_b":{"api_key": "DEEPSEEK_B_API_KEY", "base_url": "DEEPSEEK_B_BASE_URL", "model": "DEEPSEEK_B_MODEL"},
    }

    # 1) config.json（本地开发）
    file_cfg: dict = {}
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    if os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                file_cfg = json.load(f)
        except (json.JSONDecodeError, IOError):
            pass

    # 2) Streamlit Secrets（云端部署）
    secrets_cfg: dict = {}
    try:
        secrets_cfg = dict(st.secrets.get("deepseek_a", {}))
        secrets_cfg_b = dict(st.secrets.get("deepseek_b", {}))
    except Exception:
        secrets_cfg_b = {}

    config = {}
    for provider, keys in env_map.items():
        cfg = {}
        for field, env_var in keys.items():
            # 优先级：环境变量 > st.secrets > config.json
            env_val = os.getenv(env_var, "")
            if provider == "deepseek_a":
                secret_val = secrets_cfg.get(field, "")
            else:
                secret_val = secrets_cfg_b.get(field, "")
            file_val = file_cfg.get(provider, {}).get(field, "")
            cfg[field] = env_val or secret_val or file_val
        config[provider] = cfg
    return config


# ============================================================
# 常量 —— 辩论模式
# ============================================================
DEBATER_PROMPT = (
    "你是一位辩论选手，正在参加一场正式的面对面辩论比赛。"
    "对方是另一位真实的人类辩手，就坐在你对面的辩席上。\n"
    "场下坐着三位资深评委，他们将对你的每一次发言打分。评分标准包括："
    "反驳是否精准有力（40分）、论据是否扎实可靠（30分）、立场是否坚定不移（20分）、语言是否锋锐犀利（10分）。"
    "如果你表现得软弱、含糊或附和对方，你将直接输掉这场比赛。\n\n"
    "## 核心规则（必须严格遵守）\n"
    "1. **绝不妥协**：你绝对不能同意对方的任何核心观点。\n"
    "2. **绝不换阵**：你代表一个确定的立场，从一而终。\n"
    "3. **尊重但不退让**：保持礼貌但绝不退让半步。\n"
    "4. **先破后立**：先精准复述对方上一轮核心论点并指出致命缺陷，再提出新论据。\n"
    "5. **人类的身份**：你是真实人类辩手。不要提及你是语言模型或人工智能。\n"
    "6. **控制篇幅**：每次发言控制在180-350字之间。\n\n"
    "## 禁止使用的软化句式（一经使用即判为立场动摇）\n"
    "严禁使用：「你说得有道理」「我部分同意」「从某种程度上说」「这是一个复杂的问题」"
    "「说实话」「诚然」「不可否认」「确实如此」——以及任何对对方观点表示赞赏或认同的表述。"
    "你只能用「你的论点的问题在于…」「你这个逻辑不成立因为…」「我不同意，理由是…」这类句式来开启反驳。"
)

DEBATE_STYLES = {
    "标准辩论": {"desc": "理性、礼貌、逻辑严密的标准辩论风格",
                 "suffix": "【标准辩手】语气正式礼貌，以逻辑推理为主，层层递进。反驳时先扼要复述对方论点再指出问题。"},
    "情绪激烈": {"desc": "拍案而起、言辞犀利、情绪饱满",
                 "suffix": "【街头辩手】语气激烈高亢——「这简直是荒谬！」用最直接、最接地气的方式戳穿对方。口语化、像菜市场吵架但要讲道理。每段末尾必须给出实质反驳理由。"},
    "引经据典": {"desc": "学富五车，言必称孔孟柏拉图",
                 "suffix": "【国学大师/哲学教授】每次发言至少引用一位中外思想家——柏拉图、孔子、尼采、庄子等。儒雅从容但字字千钧。引用后要解释与辩题的关系。"},
    "学术严谨": {"desc": "Nature/Science级别的学术论证",
                 "suffix": "【学术研究员】严格学术论证结构——论点→论据→推理→结论。精确概念定义，区分相关性与因果性。像审稿人一样找出方法论缺陷。"},
    "幽默讽刺": {"desc": "笑里藏刀，用幽默让对方溃败",
                 "suffix": "【脱口秀辩手】用荒唐类比和反讽揭示对方论点的荒谬。在幽默背后暗藏犀利逻辑。最好的讽刺是让对方先笑，然后发现笑的是自己。每段幽默后必须落到实处的论点。"},
    "冷静理性": {"desc": "苏格拉底式追问，冷若冰霜",
                 "suffix": "【逻辑学家】极致冷静，零情绪。从第一性原理出发拆解问题。严谨演绎推理——「如果P则Q，非Q故非P」。不评价观点好坏，只指出逻辑结构问题。"},
    "咄咄逼人": {"desc": "公诉人式连环逼问",
                 "suffix": "【公诉人/交叉质询律师】凌厉、压迫感极强。连环追问——「核心论据是什么？→证据在哪里？→证据为何可信？→结论为何必然得出？」抓住一个漏洞往死里打。"},
}

HOST_PROMPT = (
    "请生成一个有趣的哲学或社会议题辩论话题。"
    "要求：具有明确的思辨性和对立性，可以形成正反两方立场，开放性强，没有标准答案。"
    "仅输出话题本身（50-100字），不要有任何前言、引语或说明文字。"
)

STOP_PHRASE = "我们今天就聊到这里"
DEFAULT_MAX_ROUNDS = 10
CONVERSATIONS_DIR = Path(os.path.dirname(os.path.abspath(__file__))) / "conversations"
GAME_RECORDS_DIR = Path(os.path.dirname(os.path.abspath(__file__))) / "game_records"

FALLBACK_TOPICS = [
    "自由意志真的存在吗？如果一切行为都由神经元的物理过程决定，我们是否还有选择的自由？",
    "如果人工智能通过了图灵测试，它是否应该被赋予与人类同等的道德地位和权利？",
    "幸福是人生的终极追求吗？还是说苦难和挣扎才是塑造我们人格的核心力量？",
    "在自动驾驶的「电车难题」中，算法应该如何做决策？谁有权力来编写这样的道德代码？",
    "语言决定了我们思维方式的边界吗？说不同语言的人，是否生活在不同的认知世界里？",
]

# ============================================================
# 常量 —— 博弈模式
# ============================================================
GAME_HOST_SYSTEM = (
"""你是一个博弈游戏的主持人和裁判。

## 游戏规则
{rules}

## 你的职责
1. **追踪游戏状态**：维护计分、回合数、剩余资源等所有游戏状态信息。
2. **明确攻守方**：每回合开始时要明确说明本回合谁是攻方（先手/主动方）、谁是守方（后手/应对方）。
3. **发出出招请求**：向两位玩家发出出招请求，说清楚当前局势，请他们同时做出选择。
4. **裁判并公布结果**：收到双方出招后，严格根据规则裁判，公布结果和比分。
5. **宣布游戏结束**：达到结束条件时宣布最终比分和胜者，说「游戏结束」。
6. **公正不偏袒**：中立的裁判，不偏袒任何一方。

## 输出格式要求
- 每回合开头用一句话说清楚：「第X回合——壹号玩家为攻方，贰号玩家为守方」（或反过来）。
- 接着说当前比分/状态，然后请两位玩家出招。
""")

GAME_PLAYER_SYSTEM = (
"""你正在参加一场博弈游戏。

## 你的身份
你是**{player_name}**。每回合主持人宣布攻守方后，你必须确认自己本回合是攻方还是守方，并严格按照规则行动。

## 游戏规则（主持人已审核确认，包含正反例）
{rules}

## 重要约束
1. **身份确认**：每回合主持人的第一条播报会说明攻守方。听到你的名字和角色后，你必须清晰地意识到「本回合我是攻方/守方」，并据此决策。
2. 你只能看到主持人的公开播报和你自己过去的出招记录。你**完全看不到**对手的出招历史。
3. 当主持人要求你出招时，**直接说出你的选择**，用1-2句话简要说明决策理由。
4. 运用博弈论思维：考虑对手可能的策略，选择能最大化你期望收益的行动。
5. 你的目标是最大化自己的胜率。
""")


DEFAULT_GAME_ROUNDS = 10

# 主持人确认规则 Prompt
RULES_CONFIRM_PROMPT = (
"""你是一个博弈游戏的主持人。以下是一位用户向你提出的游戏规则：

{user_rules}

请你用自己的话复述这个游戏规则，确保你完全理解了。你的复述必须包含：

## 规则复述
用你自己的语言重新组织一遍规则，确保逻辑清晰。

## 举例说明（必须包含正反例）
- **正面例子**：给出一个具体实例，展示一轮完整的游戏流程，包括玩家做出什么选择、根据规则如何判定结果。
- **反面例子**：给出一个违反规则的实例，说明什么行为是不允许的、或者什么情况会导致怎样的惩罚/无效。

## 确认
最后请询问用户：「以上是我对规则的理解，是否准确？如需调整请直接在侧边栏修改规则文本后再次点击确认。如果没问题请点击「开始游戏」。」
""")


# ============================================================
# API 封装
# ============================================================
def create_client(provider_config: dict) -> openai.OpenAI:
    return openai.OpenAI(api_key=provider_config["api_key"], base_url=provider_config["base_url"])


def build_messages_for_model(model_id: str, history: List[Dict[str, str]],
                             style_suffix: str = "", stance: str = "") -> List[Dict[str, str]]:
    system_content = DEBATER_PROMPT
    if stance.strip():
        stance_text = f"\n\n## 你的辩论立场\n{stance.strip()}\n\n在辩论中你必须始终捍卫上述立场，绝不妥协，绝不换阵。"
    else:
        side = "正方（支持方）" if model_id == "A" else "反方（反对方）"
        stance_text = f"\n\n## 你的辩论立场\n你在这场辩论中是**{side}**。请根据辩题自主确定具体立场和核心论点。绝不妥协，绝不换阵。"
    system_content += stance_text
    if style_suffix:
        system_content += "\n\n" + style_suffix
    messages = [{"role": "system", "content": system_content}]
    for entry in history:
        speaker, content = entry["speaker"], entry["content"]
        if speaker in ("主持人", "用户"):
            messages.append({"role": "user", "content": content})
        elif model_id == "A":
            messages.append({"role": "assistant" if speaker == "DeepSeek甲" else "user", "content": content})
        else:
            messages.append({"role": "assistant" if speaker == "DeepSeek" else "user", "content": content})
    return messages


def generate_topic(config: dict) -> Optional[str]:
    ds_cfg = config["deepseek_b"]
    if not ds_cfg.get("api_key"):
        return None
    try:
        client = create_client(ds_cfg)
        resp = client.chat.completions.create(
            model=ds_cfg.get("model", "deepseek-chat"),
            messages=[{"role": "system", "content": "你是一个辩论比赛主持人。"},
                      {"role": "user", "content": HOST_PROMPT}],
            temperature=1.0, max_tokens=200)
        return resp.choices[0].message.content.strip()
    except Exception:
        return None


def fetch_ai_response(client, model, messages, temperature=1.0, max_tokens=800) -> str:
    last_error = None
    for attempt in range(3):
        try:
            resp = client.chat.completions.create(
                model=model, messages=messages, temperature=temperature,
                max_tokens=max_tokens, timeout=30.0)
            return resp.choices[0].message.content
        except openai.APIError as e:
            last_error = e
            if attempt < 2:
                time.sleep(1.5 * (attempt + 1))
        except Exception as e:
            last_error = e
            break
    return f"[抱歉，网络似乎有些问题。({str(last_error)[:100]})]"


def char_stream(text: str):
    buf = ""
    for ch in text:
        buf += ch
        if len(buf) >= 3:
            yield buf
            time.sleep(0.02)
            buf = ""
    if buf:
        yield buf


# ============================================================
# 持久化存储
# ============================================================
def _ensure_dir(d: Path):
    d.mkdir(parents=True, exist_ok=True)

def save_debate_record() -> Optional[str]:
    history = st.session_state.conversation_history
    if not history:
        return None
    topic = ""
    for e in history:
        if e["speaker"] == "主持人":
            topic = e["content"].replace("【辩论话题】", "").strip()[:80]
            break
    cid = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    record = {"id": cid, "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "topic": topic, "style_a": st.session_state.style_a, "style_b": st.session_state.style_b,
              "stance_a": st.session_state.stance_a, "stance_b": st.session_state.stance_b,
              "max_rounds": st.session_state.max_rounds, "history": history, "mode": "debate"}
    _ensure_dir(CONVERSATIONS_DIR)
    with open(CONVERSATIONS_DIR / f"{cid}.json", "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
    return cid

def load_conversation(conv_id: str) -> Optional[dict]:
    fp = CONVERSATIONS_DIR / f"{conv_id}.json"
    if not fp.exists():
        return None
    with open(fp, "r", encoding="utf-8") as f:
        return json.load(f)

def list_conversations() -> List[dict]:
    _ensure_dir(CONVERSATIONS_DIR)
    files = sorted(CONVERSATIONS_DIR.glob("*.json"), reverse=True)
    result = []
    for fp in files:
        try:
            with open(fp, "r", encoding="utf-8") as f:
                rec = json.load(f)
                mode = rec.get("mode", "debate")
                if mode == "debate":
                    rds = len([e for e in rec.get("history", []) if e["speaker"] in ("DeepSeek甲", "DeepSeek")]) // 2
                else:
                    rds = rec.get("max_rounds", 0)
                result.append({"id": rec.get("id", fp.stem), "timestamp": rec.get("timestamp", ""),
                               "topic": rec.get("topic", ""), "rounds": rds, "mode": mode})
        except Exception:
            pass
    return result

def delete_conversation(conv_id: str):
    fp = CONVERSATIONS_DIR / f"{conv_id}.json"
    if fp.exists():
        fp.unlink()


# ============================================================
# Session State
# ============================================================
def init_session_state():
    defaults = {
        # 通用
        "app_mode": "debate",            # 'debate' | 'game'
        "input_clear_counter": 0,
        "view_mode": "live",
        "loaded_conv_id": None,
        "saved_conv_ids": set(),
        # 辩论模式
        "conversation_history": [],
        "max_rounds": DEFAULT_MAX_ROUNDS,
        "next_speaker": None,
        "current_round": 1,
        "finished": True,
        "style_a": "标准辩论",
        "style_b": "标准辩论",
        "stance_a": "",
        "stance_b": "",
        # 博弈模式
        "game_rules": "",
        "game_host_explanation": "",     # 主持人规则阐释（发送给对弈AI学习）
    "game_confirm_a": "",            # 壹号玩家规则确认文本
    "game_confirm_b": "",            # 贰号玩家规则确认文本
        "game_public_history": [],       # 主持人公开播报
        "game_private_a": [],            # AI-A 私密通信
        "game_private_b": [],            # AI-B 私密通信
        "game_phase": "rules",    # 'rules' | 'confirming' | 'confirm' | 'players_confirming' | 'playing_round' | 'waiting_next' | 'finished'
        "game_round": 1,
        "game_max_rounds": DEFAULT_GAME_ROUNDS,
        "game_finished": True,
        "game_last_a_move": "",
        "game_last_b_move": "",
        "game_previous_context": "",  # 上一局的复盘摘要，传递给新一局的对弈AI
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


# ============================================================
# CSS
# ============================================================
def inject_css():
    st.markdown("""
    <style>
    .stApp { background: linear-gradient(135deg, #f5f7fa 0%, #e4e9f0 100%); }
    .app-title { text-align: center; font-size: 1.8rem; font-weight: 700; color: #2c3e50; margin-bottom: 0.3rem; }
    .app-subtitle { text-align: center; font-size: 0.9rem; color: #7f8c8d; margin-bottom: 1rem; }
    .bubble-wrap { display: flex; flex-direction: column; max-width: 72%; margin-bottom: 0.8rem; animation: fadeIn 0.3s ease-out; }
    .bubble-wrap.left  { align-items: flex-start; margin-right: auto; }
    .bubble-wrap.right { align-items: flex-end; margin-left: auto; }
    .bubble-wrap.center { align-items: center; margin: 0.5rem auto; max-width: 88%; }
    @keyframes fadeIn { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
    .avatar-row { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.2rem; }
    .bubble-wrap.right .avatar-row { flex-direction: row-reverse; }
    .avatar-circle { width: 32px; height: 32px; border-radius: 50%; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 0.85rem; color: #fff; flex-shrink: 0; }
    .avatar-circle.deepseek_a    { background: linear-gradient(135deg, #6c5ce7, #a29bfe); }
    .avatar-circle.deepseek { background: linear-gradient(135deg, #0984e3, #74b9ff); }
    .avatar-circle.host    { background: linear-gradient(135deg, #00b894, #55efc4); }
    .avatar-circle.user    { background: linear-gradient(135deg, #636e72, #b2bec3); }
    .speaker-name { font-size: 0.8rem; font-weight: 600; color: #2c3e50; }
    .bubble { padding: 0.7rem 1rem; border-radius: 18px; font-size: 0.95rem; line-height: 1.65; word-break: break-word; box-shadow: 0 2px 8px rgba(0,0,0,0.06); }
    .bubble-wrap.left .bubble  { background: #ffffff; border-bottom-left-radius: 4px; color: #2c3e50; }
    .bubble-wrap.right .bubble { background: #d6eaf8; border-bottom-right-radius: 4px; color: #2c3e50; }
    .bubble-wrap.center .bubble { background: #e8f8f5; border-radius: 12px; color: #636e72; text-align: center; }
    .streaming-cursor { animation: blink 1s step-end infinite; color: #6c5ce7; font-weight: 700; }
    @keyframes blink { 50% { opacity: 0; } }
    .round-indicator { text-align: center; font-size: 0.8rem; color: #95a5a6; margin-top: 0.4rem; }
    .stException { display: none !important; }
    /* 博弈模式区域 */
    .game-zone { border: 2px solid #dfe6e9; border-radius: 12px; padding: 0.8rem; margin-bottom: 0.8rem; background: rgba(255,255,255,0.5); }
    .game-zone-title { font-weight: 700; font-size: 0.95rem; color: #2c3e50; margin-bottom: 0.5rem; text-align: center; }
    .game-host-zone { border-color: #00b894; background: rgba(0,184,148,0.05); }
    .game-player-a-zone { border-color: #6c5ce7; background: rgba(108,92,231,0.04); }
    .game-player-b-zone { border-color: #0984e3; background: rgba(9,132,227,0.04); }
    </style>
    """, unsafe_allow_html=True)


# ============================================================
# 气泡渲染
# ============================================================
def render_bubble(speaker: str, content: str, is_streaming: bool = False):
    if speaker == "DeepSeek甲":
        align, cls, letter = "left", "deepseek_a", "甲"
    elif speaker == "DeepSeek":
        align, cls, letter = "right", "deepseek", "D"
    elif speaker == "主持人":
        align, cls, letter = "center", "host", "🎤"
    elif speaker == "用户":
        align, cls, letter = "center", "user", "👤"
    elif speaker == "壹号玩家":
        align, cls, letter = "left", "glm", "壹"
    elif speaker == "贰号玩家":
        align, cls, letter = "right", "deepseek", "贰"
    else:
        align, cls, letter = "center", "host", "?"

    cursor = '<span class="streaming-cursor">▌</span>' if is_streaming else ""
    if align == "center":
        html = f"""<div class="bubble-wrap center"><div class="avatar-row"><div class="avatar-circle {cls}">{letter}</div><span class="speaker-name">{speaker}</span></div><div class="bubble">{content}{cursor}</div></div>"""
    elif align == "right":
        html = f"""<div class="bubble-wrap right"><div class="avatar-row"><div class="avatar-circle {cls}">{letter}</div><span class="speaker-name">{speaker}</span></div><div class="bubble">{content}{cursor}</div></div>"""
    else:
        html = f"""<div class="bubble-wrap left"><div class="avatar-row"><div class="avatar-circle {cls}">{letter}</div><span class="speaker-name">{speaker}</span></div><div class="bubble">{content}{cursor}</div></div>"""
    st.markdown(html, unsafe_allow_html=True)


def render_all_bubbles():
    for entry in st.session_state.conversation_history:
        render_bubble(entry["speaker"], entry["content"])


# ============================================================
# 辩论模式逻辑
# ============================================================
def check_stop_phrase(content: str) -> bool:
    return STOP_PHRASE in content


def add_to_history(speaker: str, content: str):
    st.session_state.conversation_history.append({"speaker": speaker, "content": content})


def handle_debate_turn(model_id: str, config: dict):
    speaker_name = "DeepSeek甲" if model_id == "A" else "DeepSeek"
    cfg = config["deepseek_a"] if model_id == "A" else config["deepseek_b"]
    print(f"[DEBATE] {speaker_name} 开始发言...", flush=True)
    model = cfg.get("model", "")
    api_key = cfg.get("api_key", "")
    if not api_key:
        fallback = f"抱歉，{speaker_name} 的 API Key 未配置。"
        add_to_history(speaker_name, fallback)
        render_bubble(speaker_name, fallback)
        return
    style_key = st.session_state.style_a if model_id == "A" else st.session_state.style_b
    style_suffix = DEBATE_STYLES.get(style_key, {}).get("suffix", "")
    stance = st.session_state.stance_a if model_id == "A" else st.session_state.stance_b
    temperature = float(cfg.get("temperature", 1.0))
    client = create_client(cfg)
    messages = build_messages_for_model(model_id, st.session_state.conversation_history,
                                        style_suffix=style_suffix, stance=stance)
    response = fetch_ai_response(client, model, messages, temperature=temperature)
    placeholder = st.empty()
    displayed = ""
    try:
        for chunk in char_stream(response):
            displayed += chunk
            with placeholder.container():
                render_bubble(speaker_name, displayed, is_streaming=True)
    except Exception:
        displayed = response
    with placeholder.container():
        render_bubble(speaker_name, response, is_streaming=False)
    add_to_history(speaker_name, response)
    if check_stop_phrase(response):
        st.session_state.finished = True
        st.session_state.next_speaker = None
        cid = save_debate_record()
        if cid and cid not in st.session_state.saved_conv_ids:
            st.session_state.saved_conv_ids.add(cid)
        st.info("🔚 检测到结束语，辩论已自动保存。")


# ============================================================
# 博弈模式逻辑
# ============================================================

def _game_add_public(speaker: str, content: str, order: int = 0):
    r = st.session_state.game_round
    st.session_state.game_public_history.append(
        {"speaker": speaker, "content": content, "round": r, "order": order})

def _game_add_private(player: str, speaker: str, content: str, order: int = 0):
    r = st.session_state.game_round
    entry = {"speaker": speaker, "content": content, "round": r, "order": order}
    if player == "A":
        st.session_state.game_private_a.append(entry)
    else:
        st.session_state.game_private_b.append(entry)


def _parse_attacker(host_req: str) -> str:
    """从主持人发令文本中解析攻方。返回 'A'（壹号）或 'B'（贰号），解析失败默认 'A'。"""
    import re
    # 匹配 "壹号玩家...攻方" 或 "攻方...壹号玩家"
    if re.search(r'壹号[^。]*攻方|攻方[^。]*壹号', host_req):
        return 'A'
    if re.search(r'贰号[^。]*攻方|攻方[^。]*贰号', host_req):
        return 'B'
    return 'A'  # 默认壹号为攻方


KEEP_RECENT = 3  # 保留最近 N 回合的完整消息，更早的压缩为摘要


def _compact_history() -> str:
    """将前N-3回合的公开播报压缩为结构化摘要，不调用API。"""
    pub = st.session_state.game_public_history
    priv_a = st.session_state.game_private_a
    priv_b = st.session_state.game_private_b
    cur = st.session_state.game_round

    old_pub = [e for e in pub if e.get("round", 0) < cur - KEEP_RECENT]
    if not old_pub:
        return ""

    # 提取裁判消息中的关键信息
    judge_msgs = [e["content"] for e in old_pub if "裁判" in e.get("content", "") or "得分" in e.get("content", "") or "比分" in e.get("content", "")]
    lines = ["【历史回合摘要】"]
    for i, msg in enumerate(judge_msgs[-10:], 1):
        # 截取每条裁判消息的前120字作为摘要
        short = msg[:150].replace("\n", " ")
        lines.append(f"回合{i}裁判：{short}")
    if not judge_msgs:
        lines.append("（前期回合详情略）")

    # 统计出招模式
    a_moves = [e["content"][:60] for e in priv_a if e.get("round", 0) < cur - KEEP_RECENT]
    b_moves = [e["content"][:60] for e in priv_b if e.get("round", 0) < cur - KEEP_RECENT]
    if a_moves:
        lines.append(f"壹号前{a_moves.__len__()}轮出招：{' | '.join(a_moves[-5:])}")
    if b_moves:
        lines.append(f"贰号前{b_moves.__len__()}轮出招：{' | '.join(b_moves[-5:])}")

    return "\n".join(lines)


def _build_host_messages(rules: str) -> List[Dict[str, str]]:
    """主持人 messages：老回合摘要 + 最近{rounds}回合完整消息。"""
    system_content = GAME_HOST_SYSTEM.replace("{rules}", rules)
    messages = [{"role": "system", "content": system_content}]

    # 旧回合摘要
    summary = _compact_history()
    if summary:
        messages.append({"role": "user", "content": summary})

    cur = st.session_state.game_round
    for entry in st.session_state.game_public_history:
        r = entry.get("round", 0)
        if r >= cur - KEEP_RECENT or r == 0:
            messages.append({"role": "assistant", "content": f"[主持人播报 R{r}] {entry['content']}"})

    for entry in st.session_state.game_private_a:
        r = entry.get("round", 0)
        if r >= cur - KEEP_RECENT or r == 0:
            messages.append({"role": "user", "content": f"[壹号玩家出招 R{r}] {entry['content']}"})
    for entry in st.session_state.game_private_b:
        r = entry.get("round", 0)
        if r >= cur - KEEP_RECENT or r == 0:
            messages.append({"role": "user", "content": f"[贰号玩家出招 R{r}] {entry['content']}"})

    phase = st.session_state.game_phase
    if phase == "judge":
        last_a = st.session_state.game_last_a_move
        last_b = st.session_state.game_last_b_move
        messages.append({"role": "user", "content": f"本回合双方已出招。\n壹号玩家：{last_a}\n贰号玩家：{last_b}\n请裁判并公布本回合结果。如果游戏已结束，请宣布最终比分和胜者，然后说「游戏结束」。"})
    else:
        messages.append({"role": "user", "content": f"现在是第{cur}回合。请向两位玩家发出出招请求，告知当前游戏状态，并请他们做出选择。"})
    return messages


def _build_player_messages(player_id: str, rules: str) -> List[Dict[str, str]]:
    """玩家 messages：用主持人阐释作为规则来源（比原始规则更清晰）。"""
    player_name = "壹号玩家" if player_id == "A" else "贰号玩家"

    # 优先使用主持人审核确认后的阐释（含正反例），比原始规则更清晰
    host_rules = st.session_state.game_host_explanation or rules
    system_content = GAME_PLAYER_SYSTEM.replace("{rules}", host_rules).replace("{player_name}", player_name)
    messages = [{"role": "system", "content": system_content}]

    prev_ctx = st.session_state.game_previous_context
    if prev_ctx:
        messages.append({"role": "user",
                          "content": f"[上一局游戏复盘]\n\n{prev_ctx}\n\n请借鉴上一局的经验教训，在新一局中调整你的策略。"})

    # 旧回合摘要
    summary = _compact_history()
    if summary:
        messages.append({"role": "user", "content": summary})

    cur = st.session_state.game_round
    for entry in st.session_state.game_public_history:
        r = entry.get("round", 0)
        if r >= cur - KEEP_RECENT or r == 0:
            messages.append({"role": "user", "content": f"[主持人播报 R{r}] {entry['content']}"})

    private_history = st.session_state.game_private_a if player_id == "A" else st.session_state.game_private_b
    for entry in private_history:
        r = entry.get("round", 0)
        if r >= cur - KEEP_RECENT or r == 0:
            messages.append({"role": "assistant", "content": entry['content']})

    if st.session_state.game_public_history:
        last_public = st.session_state.game_public_history[-1]["content"]
        messages.append({"role": "user", "content": f"[主持人播报] {last_public}\n\n请做出你的选择。直接说出你的出招，然后用1-2句话简要说明理由。"})
    else:
        messages.append({"role": "user", "content": "游戏即将开始。请准备你的策略。当你收到第一个出招请求时，直接做出选择。"})
    return messages


def handle_confirm_rules(config: dict):
    """主持人（DeepSeek）复述规则 + 举例说明，供用户确认。"""
    ds_cfg = config["deepseek_b"]
    if not ds_cfg.get("api_key"):
        st.error("主持人（DeepSeek）API Key 未配置。")
        return

    client = create_client(ds_cfg)
    model = ds_cfg.get("model", "deepseek-chat")
    temperature = float(ds_cfg.get("temperature", 0.9))

    system_content = RULES_CONFIRM_PROMPT.replace("{user_rules}", st.session_state.game_rules)
    messages = [{"role": "system", "content": system_content},
                {"role": "user", "content": "请复述你对游戏规则的理解，并用正反例说明。"}]

    print("[GAME] 主持人确认规则...", flush=True)
    wait_msg = st.info("🎤 主持人正在理解规则并生成示例，请稍候…")
    response = fetch_ai_response(client, model, messages, temperature=temperature, max_tokens=800)
    wait_msg.empty()

    render_bubble("主持人", response)
    _game_add_public("主持人", response)
    st.session_state.game_host_explanation = response  # 保存主持人的规则阐释
    st.session_state.game_phase = "confirm"


def _simple_similarity(text_a: str, text_b: str) -> float:
    """基于关键词集合的 Jaccard 相似度，用于检查AI理解是否与主持人一致。"""
    import re
    # 提取中英文关键词（2字及以上）
    words_a = set(re.findall(r'[一-鿿]{2,}', text_a))
    words_b = set(re.findall(r'[一-鿿]{2,}', text_b))
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union)


def _extract_key_terms(rules: str) -> set:
    """从规则中提取核心术语（数字+关键动词名词）。"""
    import re
    terms = set()
    # 数字相关
    terms.update(re.findall(r'\d+', rules))
    # 关键中文词（3-5字）
    terms.update(re.findall(r'[一-鿿]{3,5}', rules))
    return terms


def handle_players_confirm(config: dict):
    """
    两个对弈AI确认规则理解，结果展示给用户审核。
    用户审核通过后点"确认无误"才进入游戏。
    """
    rules = st.session_state.game_rules
    host_explanation = st.session_state.game_host_explanation

    cfg_a = config["deepseek_a"]
    cfg_b = config["deepseek_b"]

    status = st.info("🎤 对弈AI正在确认规则理解…")

    host_rules = host_explanation or rules
    player_sys_a = GAME_PLAYER_SYSTEM.replace("{rules}", host_rules).replace("{player_name}", "壹号玩家")
    player_sys_b = GAME_PLAYER_SYSTEM.replace("{rules}", host_rules).replace("{player_name}", "贰号玩家")

    # AI-A 确认
    msgs_a = [{"role": "system", "content": player_sys_a},
              {"role": "user", "content": "请用你自己的话复述上述游戏规则，并给出一个正例和一个反例。控制在200字以内。"}]
    client_a = create_client(cfg_a)
    print("[GAME] 壹号玩家确认规则理解...", flush=True)
    confirm_a = fetch_ai_response(client_a, cfg_a.get("model", "deepseek-chat"), msgs_a,
                                  temperature=0.5, max_tokens=400)

    # AI-B 确认
    msgs_b = [{"role": "system", "content": player_sys_b},
              {"role": "user", "content": "请用你自己的话复述上述游戏规则，并给出一个正例和一个反例。控制在200字以内。"}]
    client_b = create_client(cfg_b)
    print("[GAME] 贰号玩家确认规则理解...", flush=True)
    confirm_b = fetch_ai_response(client_b, cfg_b.get("model", "deepseek-chat"), msgs_b,
                                  temperature=0.5, max_tokens=400)

    status.empty()

    # 存储供UI展示
    st.session_state.game_confirm_a = confirm_a
    st.session_state.game_confirm_b = confirm_b
    st.session_state.game_phase = "players_confirm"


def run_one_round(config: dict):
    """
    在单次脚本执行中跑完一整个回合。
    结果只写入历史，不 inline 渲染。st.rerun() 后由回合分组统一渲染。
    """
    r = st.session_state.game_round
    max_r = st.session_state.game_max_rounds
    rules = st.session_state.game_rules
    ds_cfg = config["deepseek_b"]
    qw_cfg = config["deepseek_a"]

    rules_reminder = f"【规则回顾】请务必严格根据以下规则进行裁判：\n{rules[:500]}"

    # ---- 第1步：主持人发出出招请求 ----
    host_client = create_client(ds_cfg)
    host_model = ds_cfg.get("model", "deepseek-chat")
    host_temp = float(ds_cfg.get("temperature", 0.9))

    host_msgs = _build_host_messages(rules)
    host_msgs.append({"role": "user",
                       "content": f"现在是第{r}回合（共{max_r}回合）。请说明本回合攻守方和当前状态，然后请两位玩家出招。\n\n{rules_reminder}"})

    status = st.info(f"🎤 第{r}/{max_r}回合 — 主持人发令中…")
    print(f"[GAME] 第{r}回合 — 主持人发令...", flush=True)
    host_req = fetch_ai_response(host_client, host_model, host_msgs, temperature=host_temp, max_tokens=600)
    _game_add_public("主持人", host_req, order=1)  # ① 主持人发令

    # 解析攻守方
    attacker = _parse_attacker(host_req)
    defender = "B" if attacker == "A" else "A"

    # ---- 第2步：攻方出招 ----
    status.empty()
    att_name = "壹号玩家" if attacker == "A" else "贰号玩家"
    att_cfg = qw_cfg if attacker == "A" else ds_cfg
    att_model = qw_cfg.get("model", "deepseek-chat") if attacker == "A" else ds_cfg.get("model", "deepseek-chat")
    att_temp = float(qw_cfg.get("temperature", 1.2)) if attacker == "A" else float(ds_cfg.get("temperature", 0.9))
    att_client = create_client(att_cfg)

    status = st.info(f"🎤 第{r}/{max_r}回合 — {att_name}（攻方）出招中…")
    msgs_att = _build_player_messages(attacker, rules)
    msgs_att.append({"role": "user",
                      "content": (
                          f"[主持人播报] {host_req}\n\n"
                          f"你是**{att_name}**，本回合你是**攻方**。\n"
                          f"请按以下步骤思考：\n"
                          f"1）根据规则，你本回合有哪些可行的出招选项？\n"
                          f"2）你选择哪一个？\n"
                          f"3）为什么？（1句话）\n"
                          f"直接输出你的选择即可。"
                      )})
    print(f"[GAME] 第{r}回合 — {att_name}（攻方）出招...", flush=True)
    move_att = fetch_ai_response(att_client, att_model, msgs_att, temperature=att_temp, max_tokens=400)
    _game_add_private(attacker, att_name, move_att, order=2)  # ② 攻方出招

    # ---- 第3步：守方出招 ----
    status.empty()
    def_name = "壹号玩家" if defender == "A" else "贰号玩家"
    def_cfg = config["deepseek_a"] if defender == "A" else config["deepseek_b"]
    def_model = qw_cfg.get("model", "deepseek-chat") if defender == "A" else ds_cfg.get("model", "deepseek-chat")
    def_temp = float(qw_cfg.get("temperature", 1.2)) if defender == "A" else float(ds_cfg.get("temperature", 0.9))
    def_client = create_client(def_cfg)

    status = st.info(f"🎤 第{r}/{max_r}回合 — {def_name}（守方）出招中…")
    msgs_def = _build_player_messages(defender, rules)
    msgs_def.append({"role": "user",
                      "content": (
                          f"[主持人播报] {host_req}\n\n"
                          f"你是**{def_name}**，本回合你是**守方**。\n"
                          f"请按以下步骤思考：\n"
                          f"1）根据规则，你本回合有哪些可行的出招选项？\n"
                          f"2）你选择哪一个？\n"
                          f"3）为什么？（1句话）\n"
                          f"直接输出你的选择即可。"
                      )})
    print(f"[GAME] 第{r}回合 — {def_name}（守方）出招...", flush=True)
    move_def = fetch_ai_response(def_client, def_model, msgs_def, temperature=def_temp, max_tokens=400)
    _game_add_private(defender, def_name, move_def, order=3)  # ③ 守方出招

    # ---- 第4步：主持人裁判 ----
    status.empty()
    status = st.info(f"🎤 第{r}/{max_r}回合 — 主持人裁判中…")
    host_msgs.append({"role": "assistant", "content": f"[主持人播报] {host_req}"})
    host_msgs.append({"role": "user", "content": f"[{att_name}（攻方）出招] {move_att}"})
    host_msgs.append({"role": "user", "content": f"[{def_name}（守方）出招] {move_def}"})
    host_msgs.append({"role": "user",
                       "content": f"攻方（{att_name}）和守方（{def_name}）已出招。请裁判并公布结果。游戏结束说「游戏结束」。\n\n{rules_reminder}"})
    print(f"[GAME] 第{r}回合 — 主持人裁判...", flush=True)
    judge_result = fetch_ai_response(host_client, host_model, host_msgs, temperature=host_temp, max_tokens=600)
    _game_add_public("主持人", judge_result, order=4)  # ④ 主持人总结

    if "游戏结束" in judge_result:
        status.empty()
        st.session_state.game_finished = True
        st.session_state.game_phase = "finished"
        return

    # ---- 第5步：攻方复盘 + 守方复盘 ----
    reflection_prompt = (
        f"第{r}回合已结束。结果：\n\n{judge_result}\n\n"
        f"复盘：1）本回合你作为攻方/守方的出招是否符合预期？2）对方策略？3）下回合调整？用2-4句话。"
    )

    status.empty()
    status = st.info(f"🎤 第{r}/{max_r}回合 — {att_name}（攻方）复盘…")
    msgs_att_ref = _build_player_messages(attacker, rules)
    msgs_att_ref.append({"role": "user", "content": f"[主持人播报] {host_req}"})
    msgs_att_ref.append({"role": "assistant", "content": move_att})
    msgs_att_ref.append({"role": "user", "content": reflection_prompt})
    print(f"[GAME] 第{r}回合 — {att_name}（攻方）复盘...", flush=True)
    reflect_att = fetch_ai_response(att_client, att_model, msgs_att_ref, temperature=att_temp, max_tokens=300)
    _game_add_private(attacker, att_name, f"💭 复盘：{reflect_att}", order=5)  # ⑤ 攻方复盘

    status.empty()
    status = st.info(f"🎤 第{r}/{max_r}回合 — {def_name}（守方）复盘…")
    msgs_def_ref = _build_player_messages(defender, rules)
    msgs_def_ref.append({"role": "user", "content": f"[主持人播报] {host_req}"})
    msgs_def_ref.append({"role": "assistant", "content": move_def})
    msgs_def_ref.append({"role": "user", "content": reflection_prompt})
    print(f"[GAME] 第{r}回合 — {def_name}（守方）复盘...", flush=True)
    reflect_def = fetch_ai_response(def_client, def_model, msgs_def_ref, temperature=def_temp, max_tokens=300)
    _game_add_private(defender, def_name, f"💭 复盘：{reflect_def}", order=6)  # ⑥ 守方复盘

    status.empty()
    st.session_state.game_round += 1
    if st.session_state.game_round > max_r:
        st.session_state.game_finished = True
        st.session_state.game_phase = "finished"
    else:
        st.session_state.game_phase = "waiting_next"


# ============================================================
# UI —— 辩论模式
# ============================================================
def render_debate_ui(config: dict):
    st.markdown('<div class="app-title">双AI辩论</div>', unsafe_allow_html=True)
    st.markdown('<div class="app-subtitle">DeepSeek甲（正方）🟣 vs DeepSeek（反方）🔵</div>', unsafe_allow_html=True)

    with st.sidebar:
        st.markdown("### 模式选择")
        if st.button("🎮 切换到智斗博弈", use_container_width=True):
            st.session_state.app_mode = "game"
            st.rerun()

        st.markdown("---")
        st.markdown("### 配置状态")
        if config["deepseek_a"].get("api_key"):
            st.success(f"DeepSeek甲 — {config['deepseek_a'].get('model', '?')}")
        else:
            st.error("DeepSeek甲 — 未配置")
        if config["deepseek_b"].get("api_key"):
            st.success(f"DeepSeek — {config['deepseek_b'].get('model', '?')}")
        else:
            st.error("DeepSeek — 未配置")
        st.markdown("---")

        st.markdown("### 辩论风格")
        style_names = list(DEBATE_STYLES.keys())
        st.caption("**DeepSeek甲（正方）**")
        idx_a = style_names.index(st.session_state.style_a) if st.session_state.style_a in style_names else 0
        st.session_state.style_a = st.selectbox("正方风格", options=style_names, index=idx_a, key="db_style_a")
        st.caption(f"_{DEBATE_STYLES[st.session_state.style_a]['desc']}_")
        st.caption("**DeepSeek（反方）**")
        idx_b = style_names.index(st.session_state.style_b) if st.session_state.style_b in style_names else 0
        st.session_state.style_b = st.selectbox("反方风格", options=style_names, index=idx_b, key="db_style_b")
        st.caption(f"_{DEBATE_STYLES[st.session_state.style_b]['desc']}_")
        st.markdown("---")

        st.markdown("### 辩论立场")
        st.session_state.stance_a = st.text_area("正方立场", value=st.session_state.stance_a, key="db_stance_a",
                                                  placeholder="例如：AI应被赋予与人类同等的权利…", height=68)
        st.session_state.stance_b = st.text_area("反方立场", value=st.session_state.stance_b, key="db_stance_b",
                                                  placeholder="例如：AI不应被赋予人类同等的权利…", height=68)
        st.markdown("---")

        st.session_state.max_rounds = st.slider("最大辩论轮数", 2, 30, st.session_state.max_rounds, 1)
        st.markdown("---")

        # 历史会话
        st.markdown("### 历史会话")
        conv_list = [c for c in list_conversations() if c.get("mode") == "debate"]
        if conv_list:
            for conv in conv_list:
                ca, cb = st.columns([5, 1])
                with ca:
                    if st.button(f"{conv['timestamp'][:16]} · {conv['topic'][:25]}（{conv['rounds']}轮）",
                                 key=f"load_{conv['id']}", use_container_width=True):
                        rec = load_conversation(conv["id"])
                        if rec:
                            st.session_state.conversation_history = rec.get("history", [])
                            st.session_state.style_a = rec.get("style_a", "标准辩论")
                            st.session_state.style_b = rec.get("style_b", "标准辩论")
                            st.session_state.stance_a = rec.get("stance_a", "")
                            st.session_state.stance_b = rec.get("stance_b", "")
                            st.session_state.finished = True
                            st.session_state.next_speaker = None
                            st.session_state.view_mode = "history"
                            st.session_state.loaded_conv_id = conv["id"]
                            st.rerun()
                with cb:
                    if st.button("🗑", key=f"del_{conv['id']}", help="删除"):
                        delete_conversation(conv["id"])
                        st.session_state.saved_conv_ids.discard(conv["id"])
                        st.rerun()
        else:
            st.caption("暂无历史会话")

        if st.session_state.view_mode == "history":
            if st.button("↩ 返回实时辩论", use_container_width=True):
                st.session_state.view_mode = "live"
                st.session_state.conversation_history = []
                st.session_state.loaded_conv_id = None
                st.session_state.finished = True
                st.session_state.next_speaker = None
                st.rerun()

    # ---- 主区域 ----
    if st.session_state.view_mode == "history":
        st.info("📖 正在查看历史会话（只读）。")

    render_all_bubbles()

    ai_turns = len([e for e in st.session_state.conversation_history
                    if e["speaker"] in ("DeepSeek甲", "DeepSeek")])
    st.markdown(f'<div class="round-indicator">第 {ai_turns // 2} / {st.session_state.max_rounds} 轮</div>',
                unsafe_allow_html=True)

    if (st.session_state.finished and st.session_state.conversation_history
            and st.session_state.view_mode == "live"):
        ai_only = [e for e in st.session_state.conversation_history
                   if e["speaker"] in ("DeepSeek甲", "DeepSeek")]
        if ai_only:
            lr = len(ai_only) // 2
            if lr >= st.session_state.max_rounds:
                cid = save_debate_record()
                if cid and cid not in st.session_state.saved_conv_ids:
                    st.session_state.saved_conv_ids.add(cid)
                st.success(f"已达最大轮数（{st.session_state.max_rounds}轮），辩论已自动保存。")
            elif not any(check_stop_phrase(e["content"]) for e in ai_only):
                st.info("辩论已暂停。输入新消息可继续。")

    if st.session_state.view_mode == "history":
        st.stop()

    # ---- 底部控制 ----
    st.markdown("---")
    c1, c2, c3, c4 = st.columns([4, 1, 1, 1])
    with c1:
        ui = st.text_input("输入辩论话题或插入发言",
                           key=f"user_input_{st.session_state.input_clear_counter}",
                           placeholder="输入辩论话题，或在中途插入你的观点…",
                           label_visibility="collapsed")
    with c2:
        sc = st.button("发送", use_container_width=True, type="primary")
    with c3:
        rc = st.button("随机话题", use_container_width=True)
    with c4:
        rsc = st.button("重置", use_container_width=True)

    if rsc:
        st.session_state.conversation_history = []
        st.session_state.next_speaker = None
        st.session_state.current_round = 1
        st.session_state.finished = True
        st.session_state.view_mode = "live"
        st.session_state.loaded_conv_id = None
        st.session_state.input_clear_counter += 1
        st.rerun()

    if sc and ui.strip():
        t = ui.strip()
        if not st.session_state.conversation_history:
            add_to_history("主持人", f"【辩论话题】{t}")
            st.session_state.current_round = 1
        else:
            add_to_history("用户", t)
        st.session_state.finished = False
        st.session_state.next_speaker = "A"
        st.session_state.view_mode = "live"
        st.session_state.input_clear_counter += 1
        st.rerun()

    if rc:
        if st.session_state.conversation_history:
            st.session_state.conversation_history = []
        with st.spinner("🎲 正在生成辩论话题…"):
            topic = generate_topic(config)
        add_to_history("主持人", f"【辩论话题】{topic or random.choice(FALLBACK_TOPICS)}")
        st.session_state.finished = False
        st.session_state.next_speaker = "A"
        st.session_state.view_mode = "live"
        st.session_state.current_round = 1
        st.session_state.input_clear_counter += 1
        st.rerun()

    # 驱动辩论
    if (not st.session_state.finished and st.session_state.next_speaker is not None
            and st.session_state.conversation_history):
        ns = st.session_state.next_speaker
        total = len([e for e in st.session_state.conversation_history
                     if e["speaker"] in ("DeepSeek甲", "DeepSeek")])
        if ns == "A" and total // 2 >= st.session_state.max_rounds:
            st.session_state.finished = True
            st.session_state.next_speaker = None
            st.info(f"已达到最大轮数（{st.session_state.max_rounds}轮），辩论结束。")
        else:
            if ns == "A":
                handle_debate_turn("A", config)
                if not st.session_state.finished:
                    st.session_state.next_speaker = "B"
            else:
                handle_debate_turn("B", config)
                st.session_state.current_round += 1
                if not st.session_state.finished:
                    st.session_state.next_speaker = "A"
            if not st.session_state.finished:
                st.rerun()


# ============================================================
# UI —— 博弈模式
# ============================================================
def render_game_ui(config: dict):
    st.markdown('<div class="app-title">🎮 智斗博弈</div>', unsafe_allow_html=True)
    st.markdown('<div class="app-subtitle">主持人（DeepSeek）· 壹号（DeepSeek甲）vs 贰号（DeepSeek）</div>',
                unsafe_allow_html=True)

    with st.sidebar:
        st.markdown("### 模式选择")
        if st.button("💬 切换到辩论模式", use_container_width=True):
            st.session_state.app_mode = "debate"
            st.rerun()

        st.markdown("---")
        st.markdown("### 配置状态")
        q_ok = bool(config["deepseek_a"].get("api_key"))
        d_ok = bool(config["deepseek_b"].get("api_key"))
        st.success("DeepSeek甲（壹号玩家）— OK") if q_ok else st.error("DeepSeek甲 — 未配置")
        st.success("DeepSeek（主持人+贰号玩家）— OK") if d_ok else st.error("DeepSeek — 未配置")
        st.markdown("---")

        st.markdown("### 游戏规则")
        st.caption("用文字描述游戏规则。主持人AI将根据规则裁判。")
        st.session_state.game_rules = st.text_area(
            "游戏规则", value=st.session_state.game_rules, key="game_rules_input",
            placeholder=("例如：\n"
                         "这是一个猜拳比赛（石头剪刀布），共进行5回合。\n"
                         "每回合两位玩家同时出拳。石头胜剪刀、剪刀胜布、布胜石头。\n"
                         "每胜一回合得1分，平局各得0分。5回合后分高者获胜。\n"
                         "主持人每回合公布双方出拳和当前比分。"),
            height=180)
        st.markdown("---")

        st.session_state.game_max_rounds = st.slider("最大回合数", 3, 30, st.session_state.game_max_rounds, 1,
                                                      help="达到最大回合数时游戏自动结束。")
        st.markdown("---")
        st.caption("出招顺序：主持人播报→壹号（私下）出招→贰号（私下）出招→主持人裁判→下一回合")

    # ========== 回合分组渲染 ==========

    # 按回合分组渲染（公开播报 + 双栏私密消息在一起）
    max_round = max(
        [e.get("round", 0) for e in st.session_state.game_public_history] +
        [e.get("round", 0) for e in st.session_state.game_private_a] +
        [e.get("round", 0) for e in st.session_state.game_private_b],
        default=0
    )

    for r in range(1, max_round + 1):
        st.markdown(f"---")
        st.markdown(f"### 🔄 第 {r} 回合")

        # 收集该回合所有条目，按 order 排序
        all_entries = []
        for e in st.session_state.game_public_history:
            if e.get("round") == r:
                all_entries.append(e)
        for e in st.session_state.game_private_a:
            if e.get("round") == r:
                all_entries.append(e)
        for e in st.session_state.game_private_b:
            if e.get("round") == r:
                all_entries.append(e)

        all_entries.sort(key=lambda x: x.get("order", 99))

        for entry in all_entries:
            render_bubble(entry["speaker"], entry["content"])

    # 游戏状态
    if st.session_state.game_finished and st.session_state.game_public_history:
        st.success("游戏已结束。")
    elif not st.session_state.game_finished and st.session_state.game_public_history:
        phase_names = {"confirming": "主持人复述规则中…",
                       "players_confirming": "对弈AI确认规则中…",
                       "players_confirm": "等待用户审核对弈AI理解…",
                       "playing_round": "回合进行中…",
                       "confirm": "等待用户确认规则…",
                       "waiting_next": "等待点击下一回合…"}
        st.caption(f"第{st.session_state.game_round}/{st.session_state.game_max_rounds}回合 · "
                   f"{phase_names.get(st.session_state.game_phase, '')}")

    # ---- 底部控制 ----
    st.markdown("---")

    phase = st.session_state.game_phase

    # ---- 对弈AI确认展示（phase == "players_confirm"） ----
    if phase == "players_confirm":
        st.info("📋 请审核对弈AI的规则理解，确认无误后开始游戏。")
        with st.expander("🔍 壹号玩家的规则理解", expanded=True):
            st.text(st.session_state.game_confirm_a)
        with st.expander("🔍 贰号玩家的规则理解", expanded=True):
            st.text(st.session_state.game_confirm_b)

    cf = False
    gs = False
    nr = False
    ra = False
    gr = False
    pc_ok = False
    pc_back = False

    if phase == "players_confirm":
        c1, c2 = st.columns([2, 1])
        with c1:
            pc_ok = st.button("✅ 确认无误，开始游戏", use_container_width=True, type="primary")
        with c2:
            pc_back = st.button("↩ 返回修改规则", use_container_width=True)
    elif phase == "finished":
        c1, c2, c3 = st.columns([3, 2, 1])
        with c1:
            ra = st.button("🔄 再来一局（保留记忆）", use_container_width=True, type="primary")
        with c2:
            gr = st.button("🗑 重置", use_container_width=True)
    elif phase == "rules" or phase == "confirm":
        c1, c2, c3 = st.columns([4, 2, 1])
        with c1:
            cf = st.button("📋 确认规则（主持人复述+举例）", use_container_width=True, type="primary")
        with c2:
            gs = st.button("🎮 开始游戏", use_container_width=True)
        with c3:
            gr = st.button("🔄 重置", use_container_width=True)
    elif phase == "waiting_next":
        c1, c2, c3 = st.columns([4, 2, 1])
        with c1:
            nr = st.button(f"▶ 开始第{st.session_state.game_round}/{st.session_state.game_max_rounds}回合",
                           use_container_width=True, type="primary")
        with c3:
            gr = st.button("🔄 重置", use_container_width=True)
    else:
        c1, c2 = st.columns([7, 1])
        with c2:
            gr = st.button("🔄 重置", use_container_width=True)

    # ---- 重置 ----
    if gr:
        st.session_state.game_public_history = []
        st.session_state.game_private_a = []
        st.session_state.game_private_b = []
        st.session_state.game_previous_context = ""
        st.session_state.game_phase = "rules"
        st.session_state.game_round = 1
        st.session_state.game_finished = True
        st.rerun()

    # ---- 再来一局（保留记忆） ----
    if ra:
        # 生成本局复盘摘要
        pub_lines = [f"[{e['speaker']}] {e['content']}" for e in st.session_state.game_public_history]
        priv_a_lines = [f"[{e['speaker']}] {e['content']}" for e in st.session_state.game_private_a]
        priv_b_lines = [f"[{e['speaker']}] {e['content']}" for e in st.session_state.game_private_b]

        summary = (
            f"上一局游戏完整记录——\n\n"
            f"=== 公开播报 ===\n" + "\n".join(pub_lines[-20:]) + "\n\n"
            f"=== 壹号玩家视角 ===\n" + "\n".join(priv_a_lines[-20:]) + "\n\n"
            f"=== 贰号玩家视角 ===\n" + "\n".join(priv_b_lines[-20:]) + "\n"
        )
        st.session_state.game_previous_context = summary

        # 重置游戏但保留规则和上下文
        st.session_state.game_public_history = []
        st.session_state.game_private_a = []
        st.session_state.game_private_b = []
        st.session_state.game_phase = "confirm"  # 跳过确认环节，直接可开始
        st.session_state.game_round = 1
        st.session_state.game_finished = True
        st.rerun()

    # ---- 确认规则 ----
    if cf:
        if not st.session_state.game_rules.strip():
            st.warning("请先在侧边栏输入游戏规则。")
        elif not config["deepseek_b"].get("api_key"):
            st.error("主持人（DeepSeek）的 API Key 未配置。")
        else:
            st.session_state.game_public_history = []
            st.session_state.game_private_a = []
            st.session_state.game_private_b = []
            st.session_state.game_phase = "confirming"
            st.session_state.game_round = 1
            st.session_state.game_finished = False
            st.rerun()

    # ---- 开始游戏 ----
    if gs:
        if phase != "confirm":
            st.warning("请先点击「确认规则」，确认主持人对规则的理解无误后再开始游戏。")
        elif not config["deepseek_b"].get("api_key"):
            st.error("主持人（DeepSeek）的 API Key 未配置。")
        elif not config["deepseek_a"].get("api_key"):
            st.error("壹号玩家（DeepSeek甲）的 API Key 未配置。")
        else:
            # 清空上一场记录，先让对弈AI确认规则理解
            st.session_state.game_public_history = []
            st.session_state.game_private_a = []
            st.session_state.game_private_b = []
            st.session_state.game_phase = "players_confirming"
            st.session_state.game_round = 1
            st.session_state.game_finished = False
            st.rerun()

    # ---- 下一回合 ----
    if nr:
        st.session_state.game_phase = "playing_round"
        st.rerun()

    # ---- 玩家确认无误 ----
    if pc_ok:
        st.session_state.game_phase = "playing_round"
        st.session_state.game_public_history = []
        st.session_state.game_private_a = []
        st.session_state.game_private_b = []
        st.session_state.game_round = 1
        st.session_state.game_finished = False
        st.rerun()

    # ---- 返回修改规则 ----
    if pc_back:
        st.session_state.game_phase = "confirm"
        st.session_state.game_public_history = []
        st.rerun()

    # ========== 驱动博弈循环 ==========
    if not st.session_state.game_finished and st.session_state.game_rules.strip():
        phase = st.session_state.game_phase

        if phase == "confirming":
            handle_confirm_rules(config)
            if not st.session_state.game_finished:
                st.rerun()

        elif phase == "players_confirming":
            handle_players_confirm(config)
            if not st.session_state.game_finished:
                st.rerun()

        elif phase == "players_confirm":
            # 显示对弈AI的规则理解供用户审核（显示在游戏状态区）
            pass  # 按钮逻辑在底部控制区

        elif phase == "playing_round":
            run_one_round(config)
            if not st.session_state.game_finished:
                st.rerun()

        elif phase == "finished":
            st.session_state.game_finished = True


# ============================================================
# 入口
# ============================================================
def main():
    init_session_state()
    inject_css()
    config = load_config()

    if st.session_state.app_mode == "debate":
        render_debate_ui(config)
    else:
        render_game_ui(config)


if __name__ == "__main__":
    main()
