"""MemoryRepo: trí nhớ hội thoại ngắn của trợ lý (khóa keys.conversation_memory): nhãn 6 lượt gần nhất, hết hạn sau 30 phút."""
from domain.troly import memory as rules
from repositories import keys, store


def load(chat, now):
    """Các lượt còn hiệu lực của chat (rỗng nếu hết hạn hoặc kho lỗi)."""
    try:
        return rules.alive((store.get(keys.conversation_memory(chat)) or {}).get("luot", []), now)
    except Exception:
        return []


def remember(chat, intent, topic, tools, now):
    """Ghi một lượt (chỉ nhãn); lỗi kho thì bỏ qua, trợ lý vẫn trả lời bình thường."""
    try:
        key = keys.conversation_memory(chat)
        turns = rules.add((store.get(key) or {}).get("luot", []), rules.turn(intent, topic, tools, now), now)
        store.put(key, {"luot": turns}, rules.TTL_SECONDS)
    except Exception:
        pass


def clear(chat):
    try:
        store.delete(keys.conversation_memory(chat))
    except Exception:
        pass
