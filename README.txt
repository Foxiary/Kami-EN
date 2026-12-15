
BẢN 32 (6639ff):
  Translation_EN.xlsx đã được đồng bộ từ điển và liên kết (dict_sync). Sheet Dictionary và Dictionary_items cập nhật.
  Nội dung giải thích từ điển: các chuỗi giải thích nằm sẵn trong Metadata_JP và System_texts (không tạo sheet trùng).
  Các giải thích này CHƯA gắn với mã từ điển. Khi tìm được bản dịch cho chúng, đặt bản dịch vào cột C của
  Metadata_JP/System_texts rồi chạy DICT_LINK.bat (nếu từ/giải thích khớp chữ tiếng Nhật) hoặc build metadata.

BẢN 35:
  Dict_unlinked: 438 đoạn giải thích chưa link. Với đoạn nào biết mã từ điển, nhập mã (vd 辞書010) vào cột D,
  rồi chạy DICT_LINK.bat: đoạn đó được gắn vào mã, bản dịch được lấy từ sheet đã dịch (nếu có).
  Dictionary: bản dịch tên từ nằm ở cột D (Bản dịch từ). Cột C là giải thích tiếng Nhật, TRANSLATE không ghi vào đó.

BẢN 36:
  NAME.bat: gộp kiểm tra và sửa tên. Một lần chạy: tự sửa các tên sai chính tả gần giống;
    ô vẫn thiếu tên được tô đỏ ở cột C; ô đã sửa được tô xanh.
  Thiếu tên nghĩa là: câu tiếng Nhật có tên nhân vật (theo kami_xung_ho.csv và names_extra.csv)
    nhưng bản dịch không có tên tiếng Anh tương ứng. Có thể là lỗi thật (viết sai, dùng tên khác),
    hoặc báo nhầm (tên nằm trong từ khác, hoặc bản dịch dùng cách viết hợp lệ chưa có trong bảng).
    Nếu là cách viết hợp lệ, thêm vào names_extra.csv ở cột WRONG hoặc JP/EN để lần sau không báo nữa.

BAN 38 - GHI GLOBAL:
  BUILD_PATCH.bat: nếu có source\global-metadata.dat, build sẽ tạo dist\romfs\Data\global-metadata.dat
    đã ghi bản dịch (chỉ chuỗi đã dịch, không dài hơn gốc, đúng thẻ). Báo cáo: logs\metadata_patch_report.txt.
  BUILD_AND_INSTALL.bat: chép resources.assets, level0 và global-metadata.dat vào mod Eden (0100B38021590000\eng\romfs\Data).
  Đặt global-metadata.dat gốc vào thư mục source\ (cạnh source\Data).

BẢN 39:
  Translation_EN.xlsx: thay bằng file mới nhất (b8a733).
  Ghi metadata: chuỗi không đạt (dài hơn gốc, sai thẻ, lệch nội dung) chỉ bị bỏ qua, các chuỗi đạt vẫn được ghi.
    Chỉ không tạo file khi không có chuỗi nào đạt.
  Bộ lọc loại: chỉ loại trừ 'mã từ điển'. Các dòng khác có bản dịch đều được ghi.

BẢN 40:
  TRANSLATE: dòng/lô bị lỗi sẽ được bỏ qua tạm thời, các dòng khác tiếp tục dịch.
  Sau khi hết một lượt, tool tự quay lại thử các dòng lỗi (lượt 2).
  Dòng vẫn lỗi sau lượt 2 được ghi vào logs\translate_failed.txt.

BẢN 41:
  Translation_EN.xlsx: bản Translation_EN_122709 đã dọn: bỏ sheet Opening_0_01 trùng với moshikami_0_01;
    khôi phục placeholder còn sót từ thẻ gốc; bỏ (narration.)/(speaker.); bỏ dấu nháy bao ngoài và dấu chấm thừa sau nháy;
    sheet Dictionary_items: các dòng def có tên tiếng Anh thì copy vào cột bản dịch.
  TRANSLATE: dịch được các sheet metadata (Metadata_JP, Omikuji, Dict_unlinked...) theo cột "Bản dịch",
    không còn bỏ qua. Ghi đúng cột bản dịch của từng sheet.
  max_run_minutes (config): giới hạn thời gian chạy; hết giờ tool dừng và lưu, không đơ.

BAN 42:
  BUILD_PATCH.bat: tìm global-metadata.dat ở cả source\ và source\Data\ (trước đây chỉ tìm ở source\).
  Nếu có chuỗi metadata đạt, file dist\romfs\Data\global-metadata.dat sẽ được tạo ra.
  Mã [[n]] / ⟦n⟧ là placeholder tool dùng khi giữ thẻ; nếu còn sót nghĩa là một thẻ đã bị mất khi dịch.
  Không nên chỉ xóa: câu sẽ thiếu thẻ và bị báo lỗi khóa. Nên chạy NAME/TRANSLATE lại hoặc sửa tay theo thẻ gốc.

BAN 43:
  Placeholder ⟦n⟧ / [[n]] trong sheet KHÔNG được ghi nguyên vào game.
  Build khôi phục chúng từ thẻ gốc (theo thứ tự). Nếu không khôi phục được, dòng đó bị bỏ qua (giữ tiếng Nhật)
  và ghi vào logs\build_errors.txt hoặc metadata_patch_report.txt.

BẢN 44:
  Dọn sheet: placeholder trong bản dịch đã được thay bằng thẻ gốc (dòng có thẻ trong câu gốc),
  hoặc bị xóa (dòng không có thẻ). Lý do dùng placeholder khi dịch: model dễ làm hỏng thẻ nếu nhận câu có thẻ thật.

BẢN 45:
  TRANSLATE: sheet Omikuji (tiêu đề cột A là "Chỉ số metadata") trước đây bị bỏ qua. Nay được nhận và dịch.
  Số dòng "cần dịch" khi bấm TRANSLATE gồm cả Metadata_JP (chuỗi metadata, gồm cả omikuji nằm trong đó).

BẢN 46:
  config: translate_skip_metadata_jp (mặc định false).
  true: TRANSLATE bỏ qua Metadata_JP (build vẫn chạy; các dòng đó giữ tiếng Nhật).
  false: dịch cả Metadata_JP.

BẢN 47:
  TRANSLATE xử lý theo thứ tự ưu tiên: Omikuji, System_texts, UI_texts, Dictionary_items, Dict_unlinked trước;
  Metadata_JP xử lý sau cùng. Nhờ vậy khi hết giờ (max_run_minutes) các sheet nhỏ đã được dịch.
  Sheet Omikuji (tiêu đề "Chỉ số metadata") được nhận và dịch đầy đủ.

BẢN 48:
  Parser: các dòng thoại bắt đầu bằng thẻ <tips> (ví dụ <tips ...>CROW</tips>...) trước đây bị bỏ qua. Nay được giữ lại.
  Sheet Missing_tips: 353 dòng thoại bị thiếu (52 kịch bản). Dịch cột C như các sheet khác; build đọc theo ID.
  Placeholder khi dịch vẫn được khôi phục từ thẻ gốc (thẻ <tips> giữ nguyên trong bản dịch).

BẢN 49:
  Đã sửa sẵn trong sheet: điền các ô trống có cùng chữ tiếng Nhật với một bản dịch đã có (172 ô),
  đồng bộ từ điển (dict_sync), dọn placeholder/narration/nháy còn sót.
  Còn lại để TRANSLATE: các dòng chưa có bản dịch và sheet Missing_tips.

BẢN 50:
  Xóa ký hiệu ### / ＃ còn trong bản dịch tên người nói (ví dụ "Haruka###'s Mother" -> "Haruka's Mother").
  Từ điển: các định nghĩa chưa có quy tắc liên kết tự động; chỉ có mục gắn được bằng chữ khớp chính xác.

BẢN 51 (52d21c):
  Áp dụng cho Translation_EN_52d21c.xlsx: dọn placeholder, xóa ### trong bản dịch, điền ô trống có cùng chữ tiếng Nhật
  với bản dịch đã có (284 ô), đồng bộ từ điển (dict_sync).
  Sheet Missing_tips vẫn để TRANSLATE dịch.

BẢN 52:
  Lô quá lớn: gom theo max_batch_chars (3000 ký tự). Nếu API báo payload quá lớn thì tự tách đôi và gửi lại.
  Lưu: lưu sau mỗi lô (save_every_batches = 1). Chờ lỗi có thể dừng theo max_run_minutes, không còn chờ mãi.
  Từ điển: đã liên kết 3 mục giải thích (運命, CROW, 七科高校), đối chiếu với ảnh màn hình từ điển.
  Tên người nói: scripts dùng %name%の母 (không phải ハルカ＃＃＃の母). Đã thêm nhãn cho %name%の母,
    %name%の義父, 異形の者Ｅ/Ｆ vào Speaker_labels.
  Chưa xử lý: một số thẻ thoại còn thiếu (cần kiểm tra thêm), tên nhân vật phụ ngoài bảng Character_names.

BẢN 53:
  Parser giữ dòng có chữ bắt đầu bằng <wait> hoặc <clear> (trước đây bị bỏ, ví dụ <wait key="true">…しかし――。).
  Các dòng value/JumpSkip và dòng có // là lệnh/chú thích, vẫn bỏ qua.
  Dòng mới được thêm vào Missing_tips để dịch.

BẢN 55:
  max_batch_chars mặc định 12000 (trước là 3000, làm lô bị cắt còn ~2 dòng khi dòng JP dài).
  Số dòng mỗi lô vẫn theo batch của slot (lấy slot nhỏ nhất).

BẢN 56:
  Đầu ra của model là dòng đánh số (0. ...), không còn JSON. Dòng nào thiếu chỉ dịch lại dòng đó,
  không làm hỏng cả lô (lỗi "Unterminated string" trước đây).
  Lô theo số dòng lớn nhất của slot (ví dụ 30), mọi slot cùng lấy từ hàng đợi chung.
  Nếu slot 3.1 không chạy, xem log dòng "Tat slot" hoặc "bị loại" để biết lý do.

BẢN 57 (sửa các lỗi khi test game):
  1. Thoại mở đầu bị tràn dòng: build không còn đếm ký tự (52 ký tự/dòng chỉ là ước đoán). Nay đo CHIỀU RỘNG CHỮ THẬT
     bằng bảng độ rộng của font trong resources.assets (textfit.py). Khung đo từ chính kịch bản tiếng Nhật:
     thoại (có tên hoặc không tên) 22 em x 3 dòng, độc thoại 26 em x 19 dòng. Thoại không tên (＠ + khoảng trắng)
     trước đây bị xử lý như độc thoại (52 ký tự/dòng) nên tràn. config.json -> "layout" (mode "em" hoặc "chars").
  2. Đoạn dài (độc thoại) bị dồn thành một cục, phải bấm 2-3 lần: bản gốc có nhiều đoạn, mỗi đoạn hiện sau một lần bấm
     (dòng <wait key="true">). Build cũ dồn cả bản dịch vào đoạn đầu rồi xóa các dòng chữ còn lại, chỉ để lại các dòng
     <wait> trống => bấm vài lần không thấy gì. Nay bản dịch được chia lại thành từng đoạn khớp với đoạn tiếng Nhật
     (theo số câu, hoặc theo độ dài) và mỗi đoạn hiện sau một lần bấm như bản gốc.
  3. Từ điển không liên kết: (a) 52 dòng có thẻ <tips> bị máy dịch làm hỏng (thẻ rỗng / đóng trước mở / bọc sai từ):
     tipsfix.py đặt lại thẻ quanh đúng từ (fix_workbook.py làm trong sheet, build làm lại một lần nữa khi ghi);
     (b) Dict_unlinked (427 giải thích đã dịch) chưa bao giờ được ghi vào game: nay ghi theo chỉ số literal, không cần mã;
     (c) tên mục ngắn (眼福...) bản dịch dài hơn chỗ gốc nên bị bỏ qua: nay có thể đẩy ra cuối file (metadata_relocate);
     (d) sheet Dictionary_items có tiêu đề ở hàng 2 nên TRANSLATE bỏ qua: đã dời lên hàng 1, và dict_link.py không
     còn làm lại lỗi đó, không còn xóa bản dịch đã có khi chạy lại DICT_LINK; (e) bỏ dấu chấm cuối tên mục ("Fate." -> "Fate").
  4. UI chưa dịch: ~3000 chuỗi Metadata_JP đã dịch nhưng build cố ý không ghi (ghi cả sheet làm game sập vì tên định danh
     như tên hiệu ứng bị dịch). Nay chỉ ghi các CÂU hiển thị thật (kết thúc bằng ？。！… , không trùng giá trị thuộc tính
     trong script, không phải thông báo lỗi nội bộ, không có ký hiệu ①-⑳). Xem logs/metadata_written.txt.
     config.json: metadata_ui (true/false), metadata_relocate ("dict" mặc định / "all" / "off"), xem ghi chú trong file.
     Phần lớn chữ trên nút/menu nằm trong ẢNH (xem IMAGE_UI_report.txt): không phải chữ, cần vẽ lại ảnh, chưa làm.
     Bản dịch có <br> được ngắt lại theo chiều rộng thật; số thứ tự thừa đầu bản dịch ("3. You have...") bị bỏ.
  5. Sheet System_texts có dòng quá dài (tới 7949 ký tự; là các chuỗi metadata dính liền) làm TRANSLATE lỗi mãi:
     dòng dài hơn max_row_chars (mặc định 800) được cắt ở ranh giới câu/<br>, dịch từng mảnh rồi ghép lại;
     ô chỉ có chữ X (gõ tạm khi test) được coi là chưa dịch; số lượt thử lại giới hạn bởi translate_retry_passes (mặc định 3).
     Lưu ý: các dòng SYS|global-metadata|N chỉ trùng lặp Metadata_JP và build không dùng chúng.
  6. Tên NPC không dịch: make_workbook bỏ qua mọi tên người nói bắt đầu bằng %name% (%name%の母 164 dòng, %name%？ 63 dòng...)
     nên Speaker_labels không có dòng cho chúng. Đã thêm (fix_workbook.py) và make_workbook không bỏ nữa.
     Tên nhóm 異形の者Ａ-Ｆ thống nhất thành "Aberrant Being A-F".
  7. Thẻ không bao giờ bị ngắt dòng giữa chừng: bản gốc không bao giờ chẻ <tips ...>từ</tips> hay <wait key="true"> qua hai dòng,
     nên khi ngắt dòng build giữ nguyên các thẻ và cả đoạn <tips>. Đoạn <tips> dài hơn một dòng thì thu hẹp về đúng từ của mục
     (build in "thu hẹp vì quá dài"); không được thì bỏ thẻ (chữ vẫn hiện, mất liên kết) và ghi vào logs\build_errors.txt.
     Độc thoại có thẻ <wait> nằm giữa dòng (50 đơn vị) được dồn thành một trang; các <wait> thừa bị bỏ để không còn lần bấm trống.
  FIX_WORKBOOK.bat: chạy sửa sheet (tự sao lưu). FIT_CHECK.bat: kiểm tra theo chiều rộng chữ thật.
  Quy trình: FIX_WORKBOOK -> (TRANSLATE nếu còn ô trống) -> BUILD_PATCH -> thử trong game.
  CHƯA kiểm chứng trong game: toàn bộ thay đổi trên mới được kiểm tra bằng đo đạc trên file đã build.

BẢN 58 - OMIKUJI VỪA KHUNG:
  Lời bói omikuji (sheet Omikuji, 3 dòng) nay được ngắt theo BỀ RỘNG KHUNG THẬT: 22 em (patch_metadata.OMIKUJI_EM),
  đo từ ảnh chụp game (font 42,4 px/em, vùng chữ ~941 px). Trước đây ngắt theo dòng tiếng Nhật ngắn nhất của từng mục (~19 em).
  Hộp chứa đúng 3 dòng. Mục nào dịch ra quá 3 dòng sẽ đè lên dải caro: danh sách ở logs\metadata_overflow.txt
  (build báo "omikuji dài quá 3 dòng"). Hiện 0 mục.
  26 mục omikuji đã được rút gọn trong sheet Omikuji và Dict_unlinked (cũ -> mới ở logs\omikuji_shortened.txt).
  Sheet Omikuji còn lẫn 8 mục TỪ ĐIỂN có chữ 吉 (Yoshiwara, Kibi, Yoshino, Asakusa): chúng không dùng khung 22 em.
  Bản gốc workbook trước khi rút gọn: Translation_EN.backup_20261216_030026.xlsx.

BẢN 59 - CHỮ NẰM TRONG ẢNH (UI_IMAGES.bat; số "BẢN 58" trong yêu cầu đã dùng cho omikuji nên đánh số 59):
  Vì sao còn nhiều chỗ chưa dịch: chữ trên nút/menu/chân trang KHÔNG nằm trong resources.assets mà nằm trong các ảnh
  (UnityFS, mỗi file 1 Texture2D) ở RomFS Data\StreamingAssets\TexAB\texture\ui\<tên> (145 file). Bộ công cụ chữ không đụng tới được.
  Công cụ mới (chỉ thêm file mới, không sửa build_patch/patch_metadata/textfit/translate):
    xcifs.py   đọc thẳng file .xci: HFS0 -> NCA (giải mã header, khóa vùng khóa, AES-CTR) -> RomFS/IVFC, chỉ lấy file cần;
               kiểm sha256 từng khối theo cây IVFC (645 file lấy ra: 645 khớp, 0 lệch). KHÔNG in/sao chép giá trị khóa.
    unityfs.py đọc/ghi UnityFS (LZ4HC); node giữ nguyên, chỉ thay byte pixel (.resS), cùng kích thước, cùng định dạng.
    uidraw.py  xóa chữ cũ (dựng lại nền từ viền ngoài, giữ họa tiết, tính theo màu nhân alpha) rồi vẽ chữ Anh: co chữ cho vừa khung,
               viền/halo/đổ bóng, lấy màu chữ cũ.
    uitex.py   dòng lệnh chính. ui_images.json = bảng dịch. UI_IMAGES.bat = chạy trọn quy trình. config.json có khóa TÙY CHỌN
               "ui_images" (xci, keys, dump_dir, sheet, categories); xóa khối này thì các phần khác không đổi.
    scenetex.py ảnh KHÔNG nằm trong bundle mà nằm thẳng trong scene: Data\sharedassets0.assets (pixel ở sharedassets0.assets.resS,
               DXT5, xếp khối kiểu Switch). Khóa trong bảng: "sharedassets0/tip" (tip = dải chân trang 選択/決定/戻る của màn Load/Save,
               1920x64). Chỉ viết lại các khối 4x4 có pixel bị sửa; mọi khối khác giữ NGUYÊN byte gốc. Chỉ file .resS đổi (cùng kích
               thước 2.437.152 B), sharedassets0.assets không đụng tới. Cần chép dist\romfs\Data\sharedassets0.assets.resS vào mod.
  Lệnh (chạy với python -I):
    UI_IMAGES.bat                 lần đầu: extract -> build -> check. Lần sau: build -> check.
    UI_IMAGES.bat preview         chỉ ghi ảnh trước/sau vào logs\ui_preview (không ghi file game).
    UI_IMAGES.bat install         như trên rồi chép vào thư mục mod của emulator: Ryujinx %APPDATA%\Ryujinx\mods\contents\0100B38021590000\eng\romfs\Data
                                  (ưu tiên khi thư mục này có), nếu không thì Eden %APPDATA%\eden\load\0100B38021590000\eng\romfs\Data. Chép cả
                                  StreamingAssets\TexAB\texture\ui\* lẫn Data\sharedassets0.assets.resS. KHÔNG chép khi Ryujinx đang chạy (mod chỉ áp
                                  dụng lúc mở game, và Ryujinx đọc file mod trong lúc chạy). Chưa chạy bước install này trong phiên làm việc.
    uitex.py extract [--xci ..] [--keys ..]   XCI -> source\xci_dump (chỉ ảnh theo categories, mặc định ui). Khóa mặc định
                                  %APPDATA%\Ryujinx\system\prod.keys. Cần XCI đầy đủ (14,9 GB), không cần chạy lại.
    uitex.py export [--only ..]   bundle -> PNG (đã lật đúng chiều) để đo hộp.
    uitex.py detect TÊN [--roi x,y,w,h] [--thr N] [--gap N] [--white] [--neutral]   gợi ý các dòng chữ; ghi logs\ui_detect\TÊN.png.
    uitex.py preview|build [--only TÊN ..] [--dry-run]   build ghi dist\romfs\Data\StreamingAssets\TexAB\texture\ui\TÊN
                                  (file có sẵn được chép vào dist_backup_ui_images_<giờ> trước khi ghi), rồi tự kiểm lại.
    uitex.py check                đọc lại các file đã build, so với bản gốc (xem bên dưới).
    uitex.py csv-export | csv-import   bảng dịch ra/vào CSV cho người dịch (texture, id, box, jp, en, note).
  Bảng ui_images.json: textures -> TÊN ảnh -> danh sách mục. Mục: id, box [x,y,w,h] (pixel trong PNG export, gốc trên-trái) = vùng
    chữ Nhật cũ, jp (ghi chú), en (rỗng = bỏ qua), also [[x,y,w,h]..] = các trạng thái khác của cùng nút. Tùy chọn: font (gothic,
    gothic_bold, gothic_light, ui, ui_semibold, serif, tech hoặc đường dẫn TTF; thêm tên riêng ở "fonts"), size/max_size/min_size,
    align (left|center|right), valign, color ("auto" = màu chữ cũ), outline [px,màu]/halo, shadow, bg (auto|box|keep|fill:#rrggbb),
    erase [x,y,w,h] (vùng xóa riêng), pad, thr/grow (độ nhạy xóa), dx/dy, ss, bold, opacity, spacing.
    Font hệ thống dùng tên Windows (YuGothB.ttc, segoeui, georgia...). Máy khác không có font thì đưa TTF vào "fonts".
  Đã làm (25 ảnh, 157 mục, 173 hộp chữ): chữ phụ dưới 4 nút title_03; chân trang nút bấm của adv_menu00/02, backlog, nameentry_00,
    option_00, qload, sp_dictionary/gallery/menu/movie/profile/sound; "Contents Guide" (dòng mô tả góc phải trên) của 12 màn;
    chú thích trên các nút của adv_menu01, sp_menu_01 (2 trạng thái), option_01/02; nameentry_01 (Family/First Name, Done/Clear/Erase,
    ABC/123/Sym thay 英/数/記); status_01 (Affection/Awakening); sp_memory_01 (Ruin/Truth/Chaos/Return/Finale) và sp_memory_00 (Locked/
    Unlocked); help (10 dải chân trang); title_00 (Press the + button or touch the screen); sharedassets0/tip (chân trang màn Load/Save).
    title_00 chứa HAI bản chữ Nhật chồng nhau trong game (dải sáng có chữ xám đậm và dải xanh có chữ trắng, lệch nhau đúng
    +582 px theo y và -770 px theo x). Hai bản phải dùng CÙNG cỡ chữ, CÙNG căn lề (center) và hộp lệch đúng khoảng đó, nếu không
    chữ bị bóng đôi (đã gặp trong game: báo "shadow mismatch"; đã sửa, xem trạng thái kiểm chứng bên dưới).
  CHƯA làm. Biết còn tiếng Nhật: keyhelp (bảng hướng dẫn kiểu PS Vita, có thể không dùng trên Switch), caution (cảnh báo bản quyền),
    sp_profile_02_ch* (hỏi đáp nhân vật), omikuji / adv_05 / adv_08 / status_02_01 (chữ nghệ thuật hoặc tấm tiêu đề, cố ý để nguyên).
    Chưa khảo sát kỹ, có thể còn chữ: sp_profile_01/03, sp_dictionary_01/02, sp_gallery_01, sp_movie_01, sp_bp_*, sp_bpscenario_*,
    saveload_*, qload_01/02, status_00/02/03, adv_00. Danh sách tên ảnh: IMAGE_UI_report.txt.
    Thêm mục: export PNG -> đo hộp bằng detect -> thêm vào ui_images.json -> preview -> build.
  Đã kiểm bằng cách ĐỌC LẠI FILE: uitex.py check + một lần đọc độc lập bằng UnityPy trên 25 file build ra: số object (2/bundle), số
    Texture2D (1), rộng/cao, định dạng (RGBA32 hoặc RGB24), mip, kích thước + offset m_StreamData, danh sách node: giống bản gốc 25/25;
    node không phải pixel giống từng byte; pixel khác chỉ nằm trong các hộp đã khai báo; giải mã bằng UnityPy trùng bộ giải mã riêng.
    Bundle nén lại bằng LZ4HC nên kích thước FILE khác bản gốc (thường nhỏ hơn); kích thước dữ liệu pixel thì y hệt.
  ĐÃ KIỂM TRONG GAME (Ryujinx 1.4.0, ảnh chụp màn hình của người dùng + log, 16/12/2026): Ryujinx báo "Replaced 28 file(s)"
    (25 bundle + level0 + resources.assets + metadata) và màn hình tiêu đề hiện "Press the + button or touch the screen." bằng tiếng Anh,
    tức là game NHẬN bundle ảnh thay thế trong romfs mod và không đòi CRC của TexAB.manifest. Dialog "システムデータの読込Completed." cho
    thấy metadata cũng được nạp.
    Ảnh chụp màn Load sau khi chép sharedassets0.assets.resS: chân trang hiện "Select / Confirm / Back" đúng chỗ, không lệch, các
    biểu tượng (cần D-pad, A, B) giữ nguyên => đường mod cho file .resS của scene cũng hoạt động.
  CHƯA KIỂM TRA TRONG GAME: (1) title_00 sau khi sửa lệch hai bản chữ (đã chép vào mod, chưa có ảnh chụp mới; trong ảnh chụp
    trước khi sửa chữ bị bóng đôi), (2) hiển thị đúng, không cắt/lệch của các ảnh còn lại ngoài title_00 và chân trang tip
    (mới chỉ xem trên ảnh giải mã lại bằng UnityPy). Hộp chữ đo bằng mắt trên ảnh export: xem logs\ui_preview\*.png
    (cảnh báo "small"/"OVERFLOWS" in ra khi preview/build).
  Màn Load còn tiêu đề "ロード" và các dòng thông báo "システムデータの...": đây là chuỗi trong global-metadata (không phải ảnh); bộ lọc của
    patch_metadata chỉ ghi các câu kết thúc bằng ？。！… nên cụm danh từ ngắn như "ロード", "システムデータの読込/削除/記録" (literal 14903-14905,
    14905 ghép với 14739 "を\n完了しました。") chưa được dịch. Việc đó thuộc phần chữ (build_patch/patch_metadata), không thuộc UI_IMAGES.

BẢN 60 - SAVE LỆCH DÒNG THOẠI, SHEET CHOICES, ẢNH OMIKUJI (16/12/2026):
  1) Cùng một ô save, mở bằng bản gốc và bằng mod ra hai đoạn thoại khác nhau. NGUYÊN NHÂN (đọc từ file save, chưa thử trong game):
     game lưu vị trí đọc dở của kịch bản là một OFFSET trong file script: trong MoshiPlaySaveData<N> (blob .NET BinaryFormatter,
     bản ghi LteSaveData/DBItem) sau tên kịch bản "moshikami_0_02" ... chuỗi chế độ "dialogue" có HAI số nguyên, số thứ hai là con trỏ
     = 2 x (chỉ số ký tự trong chuỗi script đã bỏ BOM), trỏ đúng đầu dòng "＠tên" của đoạn thoại. Kiểm chứng trên hai ô save thật:
     ô "02" (lưu từ bản gốc) 31086 = ký tự 15543 = dòng "＠%name%" của câu "（資格？ ..."; ô "01" (lưu từ một bản mod cũ) trỏ đúng câu đó
     trong bản mod cũ. Bản mod chữ dài hơn ~17% (853.212 -> 1.000.356 B với moshikami_0_02) nên cùng offset rơi vào câu khác. Không thấy
     checksum trong file save (không có crc32/adler32/md5/sha1/sha256 của phần dữ liệu); hai bản sao thư mục 0\ và 1\ giống hệt nhau.
     LỖI RIÊNG CỦA BUILD (đã sửa): script gốc bắt đầu bằng BOM + "\r\n//", build đọc bằng decode('utf-16')[1:] nên làm mất ký tự '\r' đầu
     tiên khi ghi lại; mọi offset của mod lệch thêm 1 ký tự dù đoạn text không đổi. build_patch.py nay ghi lại đúng ký tự đầu (heads).
     Không có cách làm cho offset mod trùng bản gốc (chữ Anh dài hơn chữ Nhật, không chèn được vào cùng chỗ), nên save phải được ĐỔI.
  2) build_patch.py ghi thêm bản đồ offset: dist\offset_map.json (+ bản lưu theo mã build ở dist\offset_maps\<mã>.json). Với mỗi kịch bản
     có đổi: các khối [gốc_từ, gốc_đến, mod_từ, mod_đến) là cụm dòng bị thay/xoá (thoại, tên người nói, lựa chọn; tách ở mỗi dòng "＠");
     ngoài khối thì vị trí mod = vị trí gốc + hằng số. 113 kịch bản, 54.998 khối, ~1,4 MB.
     save_convert.py selftest: với tất cả 113 kịch bản, 55.111 đoạn KHÔNG đổi giữa gốc và mod trùng từng ký tự, đổi đi đổi lại về đúng chỗ cũ.
  3) save_convert.py (SAVE_CONVERT.bat): đổi con trỏ trong save giữa bản gốc <-> mod (và giữa các build qua --from <mã build>), đồng thời thay
     chữ "Details" của ô save (FileTime) bằng đoạn thoại ở vị trí mới. Mặc định chỉ in kế hoạch; --apply sao lưu cả thư mục save vào
     save_backups\<giờ>\ rồi ghi (file save giữ nguyên độ dài, chỉ đổi 4 byte). Từ chối ghi khi thấy Ryujinx/Eden/yuzu đang chạy.
       show <thư mục save>      liệt kê từng ô: kịch bản, con trỏ, đoạn thoại tương ứng ở bản gốc và mod, nhận ra save thuộc layout nào.
       convert ... --from auto  (mặc định) so chữ Details với đoạn thoại tại con trỏ để biết save đang ở layout gốc hay mod;
                  --from text   save từ một bản mod cũ không còn bản đồ: tìm đoạn thoại trong bản gốc theo chữ Details (cần đủ dài, duy nhất).
                  --to orig     đổi ngược về bản gốc.
     QUY TẮC: save tạo bằng bản gốc phải đổi sang mod trước khi nạp trong mod; save tạo trong mod chỉ đúng với ĐÚNG build đó. Mỗi lần
     build lại mà chữ thay đổi thì offset đổi: trước khi cài build mới, giữ dist\offset_maps\<mã build cũ>.json để đổi save cũ sang build mới
     (convert --from <mã cũ> --to mod). Chữ "đã đọc" (đọc rồi mới được tua) nếu game lưu theo offset thì cũng lệch; chưa kiểm.
     Chạy thử (dry-run) trên save thật (Ryujinx save 0000000000000006): ô "01" (từ mod cũ, --from text) và ô "02" (từ bản gốc) cùng quy về câu
     "(The right? What on earth is that about...?" tại đầu dòng "＠Haruka". CHƯA ghi vào save thật, CHƯA thử nạp trong game.
  4) 96 dòng thoại vẫn còn tiếng Nhật trong 33 sheet moshikami_* (cột C trống hoặc chỉ đổi dấu câu) đã dịch tay. Sheet mới "Choices" (345 dòng,
     ID = Choice|<chữ Nhật>): chữ trên nút lựa chọn nằm trong thuộc tính value của <case value="..." block="...">, không phải dòng thoại.
     build_patch.py chỉ thay value (đích nhảy là block, không đổi), 398 dòng; bản .kaiso và LTStart (menu debug) không đụng tới.
     Bản sao trước khi sửa: Translation_EN.backup_20261216_052211.xlsx.
  5) Ảnh: adv_05 (tiêu đề màn chọn "どうしよう？" -> "What should I do?", 2 bảng) và 3 ảnh omikuji bằng omikuji_art.py (python -I omikuji_art.py
     preview | build): sp_omikuji_00 tiêu đề "Omikuji" (Cambria Bold Italic; vùng xoá gồm cả đường kẻ đen dưới tiêu đề vì chữ gốc dính vào nó,
     đường kẻ vẽ lại 2 px); sp_omikuji_01 dải dọc, mỗi viên thoi một âm O / Mi / Ku / Ji; sp_omikuji_03 là sprite sheet: 8 chữ bậc (Great Fortune,
     Medium Fortune, Minor Fortune, Fortune, Misfortune, Great Misfortune; tô gradient lấy từ chữ cũ bằng bình phương tối thiểu + viền trắng + quầng
     sáng), khung "第 番" thành "No." ở ô bên trái, chữ số 〇一...九 thành 0..9. Đã chép 29 bundle + sharedassets0.assets.resS vào thư mục mod Ryujinx
     (SHA-256 khớp dist); resources.assets, level0, metadata cũng đã cập nhật. Chưa xem trong game.
     Tồn đọng: adv_08 (tiêu đề "もし、神様がいるとするならば"), keyhelp, caution, sp_profile_02_ch*. Chữ bậc trong lời bói (sheet Omikuji) dùng
     "great fortune/minor fortune/great misfortune" nên khớp với ảnh. Sheet Dictionary ghi "Nanashina High School", thoại ghi "Nanaka High School".

BẢN 61 - NHÃN NGẮN TRONG METADATA (META_FIX.bat, metafix.py, metadata_extra.json; 16/12/2026):
  Vì sao còn "ロード" / "セーブデータ01" / "システムデータの読込Completed.": patch_metadata chỉ ghi CÂU (kết thúc bằng ？。！…) vì từng dịch cả
  sheet làm game sập (tên định danh bị dịch). Các nhãn danh từ ngắn nằm ngoài bộ lọc đó. Bước MỚI, tùy chọn, chạy SAU BUILD_PATCH (không sửa
  build_patch/patch_metadata/textfit/translate): metafix.py ghi đè đúng 7 literal theo chỉ số, danh sách ở metadata_extra.json:
     15120 ロード -> Load            14971 セーブ -> Save            14972 セーブデータ{0:D2} -> Save Data {0:D2}
     14903/14904/14905 システムデータの削除/記録/読込 -> System data deletion / save / load
     14739 "を\n完了しました。" (pipeline đã ghi "Completed.") -> " completed."  => hộp thoại đọc "System data load completed."
  An toàn: mỗi mục có chữ Nhật gốc, phải KHỚP metadata nguyên bản lấy từ XCI (source\xci_dump\Data\Managed\Metadata) ở đúng chỉ số, nếu không bị
  từ chối; chuỗi dịch ngắn hơn chỗ gốc nên ghi tại chỗ (không chồng vùng chuỗi khác), nếu không thì nối vào cuối file như patch_metadata;
  sau khi ghi đọc lại: header, mọi hàng bảng khác và mọi byte khác giữ nguyên; chạy lại lần 2 không đổi gì. Kiểm script (resources.assets):
  không chuỗi nào trong số này là tên định danh; "セーブ" chỉ nằm trong chú thích // và "ロード" chỉ trong lời thoại.
  Lệnh:  META_FIX.bat            chỉ xem sẽ đổi gì ở dist\romfs\Data\global-metadata.dat
         META_FIX.bat apply      ghi vào dist (file cũ lưu ở dist_backup_metafix_<giờ>)
         META_FIX.bat install    như apply, và ghi cả bản trong thư mục mod Ryujinx (nếu Ryujinx đang giữ file thì ghi đè trực tiếp;
                                 phải mở lại game mới thấy). Chỉ 7 literal trên khác so với bản đang cài.
  PHẢI CHẠY LẠI SAU MỖI LẦN BUILD_PATCH: build_patch dựng lại dist\romfs\Data\global-metadata.dat từ đầu nên mất các thay đổi này.
  Đã chạy: dist và bản trong thư mục mod Ryujinx (cả hai trùng SHA-256 và chỉ khác bản cũ ở 7 literal này). Người dùng mở lại game
  và báo "looks good" (16/12/2026): chưa ghi lại từng màn cụ thể, nên các màn Save/xóa/ghi system data chưa được xác nhận riêng.
  Rủi ro đã biết: "セーブ" (tiêu đề màn Save) và "セーブデータ{0:D2}" (tên ô) giả định chỉ dùng để HIỂN THỊ. "ロード" và "システムデータの読込"
  đã thấy hiển thị trong ảnh chụp game. Nếu sau khi đổi mà màn Load không còn liệt kê ô save, xóa mục 14972 khỏi metadata_extra.json rồi chạy lại.
  Các nhãn ngắn khác vẫn tiếng Nhật chưa động tới vì chưa chứng minh được là chuỗi hiển thị (có thể là khóa/cờ như "エース帰還レター").

BẢN 61 - MÀN HỒ SƠ NHÂN VẬT (sp_profile_02_ch0..3 và điều kiện mở khoá) (16/12/2026):
  Nhãn bên trái danh sách hồ sơ (名前, 誕生日, 趣味, 特技, 貴方の秘密を教えて; 励まして... ; 弱音を吐いて... ; 世界最後の日には何をする？...) là ẢNH
  sp_profile_02_ch0..ch3 (720x1408 RGBA, nền trong suốt): mỗi ảnh 5 nhãn x 4 trạng thái, mỗi hộp chữ nằm trong dải cao 70 px (hộp thứ n:
  y = 70n). 4 trạng thái: xanh #0076ff viền trắng 2 px, đen #191d22 phẳng, đen #0f1315 viền #dbe0e5 1 px, xám #92979b phẳng. Icon tròn (x<62)
  không đụng tới (đã kiểm: cột icon giống từng pixel). 80 mục trong ui_images.json (id ch<N>.<nhãn>.<trạng thái>), font georgiab.ttf, cỡ tối đa 30
  (hai nhãn dài của ch3 khoá cỡ 25 ở cả 4 trạng thái). RGB dưới vùng alpha=0 đặt đúng như ảnh gốc (trắng / màu chữ của trạng thái) để không viền trắng khi game thu phóng.
  Dịch: Name / Birthday / Hobbies / Special skill / Tell me your secret; Encourage me / Praise me / Confess to me / Act like a child / Celebrate me;
  Show your weakness / Get angry at me / Tell me a lie / Comfort me / Apologize to me; What would you do on the last day of the world? /
  What would you do if you woke up as a woman? / So, how was it? (After the truth) / Kiss me / Propose to me.
  Dòng "Open condition" bên dưới là CHỮ ĐỘNG (không phải ảnh): chuỗi trong global-metadata.dat (Metadata_JP, 15 dòng "<nhân vật><帰還|混沌|真相>ＥＤをみる" +
  "何れかのキャラクターＥＤを見る"). Bản dịch đã có trong sheet nhưng KHÔNG được ghi vì patch_metadata.ui_candidate chỉ cho qua câu có dấu kết câu (。！？…).
  Cách sửa: config.json có khoá mới metadata_ui_extra = danh sách regex (khớp toàn chuỗi) cho những câu hiển thị không có dấu kết câu; patch_metadata.collect
  gọi is_extra_ui (vẫn loại tên định danh/chuỗi giống mã). Cột "Bản dịch" của Metadata_JP là bản dịch máy cho CẢ chuỗi lỗi/mã định danh (2.924 dòng bị
  ui_candidate loại), nên không được nới điều kiện chung. 16 dòng đã viết lại: "View Ace's Return/Chaos/Truth ending" ... "View any character's ending"
  (tên ending theo ảnh sp_memory_01: Return/Chaos/Truth; tên nhân vật theo chính ảnh màn này: Kyo, Syuri; thoại vẫn viết Kyou, Shuri: chưa thống nhất).
  Build: metadata 631 -> 647 chuỗi (ui 71 -> 87, tất cả ghi tại chỗ). resources.assets KHÔNG đổi (sha256 trùng trước/sau, mã build 0abe18a7f9dc), nên con trỏ trong
  save vẫn đúng. Đã chép 4 bundle + global-metadata.dat vào thư mod Ryujinx (SHA-256 khớp); sao lưu bản metadata cũ ở dist_backup_installed_<giờ>. Chưa xem trong game.
  Còn tiếng Nhật trên màn này: nội dung hồ sơ (các dòng trả lời khi đã mở khoá) chưa khảo sát; chữ trong khung phải đang trống vì mục còn khoá.

BẢN 62 - REPO GITHUB VÀ RELEASE (16/12/2026):
  Thư mục này nay là repo git: https://github.com/Foxiary/Kami-EN (công khai, nhánh main). .gitignore loại source\, dist\, dist_backup*\, save_backups\,
  release\, logs\, *.bak*, Translation_EN.backup_*.xlsx và .env. Khi commit chỉ thêm file theo tên (không "git add -A"), kiểm lại bằng git status trước khi push.
  Release v0.1.0-test: KamiEN-v0.1.0-test.zip (KamiEN\romfs\Data\..., 37 file, trùng từng byte với thư mục mod Ryujinx đang cài) + SHA256SUMS + offset_map.json
  (bản đồ của build 0abe18a7f9dc, dùng cho save_convert.py).
  PACK_RELEASE.bat <phiên bản> (PACK_RELEASE.py): đóng zip từ dist\romfs và ĐỌC LẠI từng file trong zip. Ánh xạ đường dẫn: dist\romfs\level0 -> Data\level0,
  dist\romfs\Data\global-metadata.dat -> Data\Managed\Metadata\global-metadata.dat. Không đóng dist\romfs\Data\resources.resource (bản cũ 228 MB, không thuộc bản vá).
  Từ chối đóng khi: thiếu file, META_FIX chưa chạy sau lần BUILD_PATCH gần nhất (metafix.py báo còn literal cần ghi), hoặc offset_map.json không cùng build với resources.assets.
  Thứ tự phát hành: BUILD_PATCH -> META_FIX apply -> UI_IMAGES (và omikuji_art.py build) -> PACK_RELEASE <phiên bản> -> gh release create v<phiên bản> --repo Foxiary/Kami-EN
  kèm 3 file trong release\.
  BUILD_AND_INSTALL.bat đã sửa: trước đây chép level0 từ dist\romfs\Data\level0 (không tồn tại, lỗi bị 2>nul nuốt nên level0 không bao giờ được cài) và đặt metadata ở
  Data\ thay vì Data\Managed\Metadata\. Nay chép từ dist\romfs\level0, đặt metadata đúng chỗ và chạy metafix.py --apply sau build. Chưa chạy bản sửa này (đích vẫn là Eden).
  Chưa kiểm trong game: omikuji, tiêu đề màn chọn, nhãn hồ sơ nhân vật, nhãn Save/Load, save đã đổi (xem README.md, mục State).
