"""Trích xuất chuỗi IL2CPP từ global-metadata.dat (bảng string literal, v31).
Layout đã kiểm chứng: bảng literal tại offset 256, tổng byte 141344 (mỗi mục 8 byte: độ dài uint32, dataIndex int32),
vùng dữ liệu bắt đầu tại 141600. Dùng: python tools/extract_metadata.py global-metadata.dat out.json"""
import struct, sys, json
def literals(path):
    b = open(path, 'rb').read()
    lit_off, lit_bytes, data_off = 256, 141344, 141600
    out = []
    for i in range(lit_bytes // 8):
        L, di = struct.unpack_from('<II', b, lit_off + 8 * i)
        out.append(b[data_off + di: data_off + di + L].decode('utf-8', 'replace'))
    return out
if __name__ == '__main__':
    json.dump(literals(sys.argv[1]), open(sys.argv[2], 'w'), ensure_ascii=False)
    print('ok')
