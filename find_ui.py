"""In danh sách chữ UI tiếng Nhật tìm được trong level0 (dùng cho nút FIND_UI)."""
import sys, ui
path = sys.argv[1] if len(sys.argv) > 1 else 'source/Data/level0'
hits = ui.find_ui(path)
seen = {}
for pid, off, t in hits:
    seen.setdefault(t, []).append(f'{pid}@{off}')
for t, places in seen.items():
    print(f'{len(places)} chỗ | {t} | {", ".join(places[:3])}')
print(f'tổng: {len(hits)} chỗ, {len(seen)} chuỗi khác nhau')
