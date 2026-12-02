# Thay đổi

Theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/); phiên bản theo
[SemVer](https://semver.org/lang/vi/).

## [Chưa phát hành]

### Thêm

- **`@<hạ tầng>_on_connect` / `@<hạ tầng>_on_disconnect`** cho MQTT, RabbitMQ,
  Redis, Kafka — chạy code khi mất kết nối và khi nối lại. Chỉ báo khi trạng
  thái đổi; tắt app hay broker chưa từng lên thì không gọi `on_disconnect`.
- **`broker_status()`** — trạng thái kết nối lúc này của cả bốn, đọc từ RAM
  (~260 ns một lần gọi), gọi liên tục cũng được.
- **Biến `APP_REDIS__HEALTH_CHECK_SECONDS` / `APP_KAFKA__HEALTH_CHECK_SECONDS`**
  (mặc định 5) — nhịp kiểm tra để biết Redis/Kafka đứt, vì cả hai thư viện tự
  nối lại mà không báo gì.
- **`@entity_subscriber` — nghe thay đổi của entity**, bản của
  `EntitySubscriberInterface` (TypeORM) khai như provider kiểu NestJS:
  `after_load`, `before_insert`/`after_insert`, `before_update`/`after_update`,
  `before_remove`/`after_remove`, với `event.database_entity` và
  `event.updated_columns`. Không truyền entity thì nghe tất cả (như bỏ
  `listenTo()`). Handler chạy trong cùng transaction với lời ghi. Khai method mà
  khung chưa có (`before_soft_remove`, `*_transaction_*`, `*_query`) thì app báo
  lỗi ngay lúc khởi động thay vì im lặng không bao giờ chạy.

  Thêm hai thứ TypeORM không có: **`event.operation_id`** (mọi sự kiện của cùng
  một lời gọi ghi mang chung một mã) và **sự kiện cho bản ghi con bị `on_delete`
  đụng tới** — xoá camera thì log bị CASCADE có `after_remove`, ghi chú bị
  SET NULL có `after_update`, đều kèm `event.cascaded_from="Camera"`. Xem
  [docs/subscribers.md](docs/subscribers.md).
- **`event.request` — chính request đang gây ra lời ghi**, để handler đọc
  header/query/cookie (token Keycloak hay JWT chẳng hạn) mà không phải truyền
  tham số xuyên suốt. Là `Request` với HTTP, `WebSocket` với tin nhắn WS, và
  `None` khi lời ghi đến từ worker/cron/script. Đọc ở nơi khác bằng
  `fastapi_modular.core.context.get_request()`.
- **`fam module <tên> --rabbitmq | --redis | --mqtt | --kafka`** — sinh MỘT file
  service cho hạ tầng đó (tiêm client, hàm gửi, hàm nghe, `is_online()`,
  `on_connect`/`on_disconnect`), không kèm CRUD. Ghép nhiều cờ được.

### Đổi

- **Backend `memory` trả bản sao ở mọi lượt đọc** (`get`, `find`, `find_one`,
  `query().all()`) và cất bản sao khi `save()`, thay vì đưa thẳng object đang
  nằm trong bảng. Nhờ vậy `event.database_entity` và `event.updated_columns`
  đúng cả trên `memory`: trước đây đọc lên rồi sửa tại chỗ là đã sửa luôn "bản
  cũ", nên `updated_columns` rỗng trong khi SQL cho đủ hai cột. **Kéo theo:**
  sửa object đọc lên mà không gọi `save()` thì bảng không đổi theo nữa — SQL
  vốn đã vậy, giờ `memory` thôi nói dối.
- **`fam module <tên> --gateway` không còn sinh kèm CRUD.** Tên chưa có thì tạo
  module chỉ có gateway; muốn cả hai thì chạy `fam module <tên>` trước.
- `KafkaBroker.connected` báo đúng khi cụm chết — trước đây nó `True` suốt vì chỉ
  kiểm producer còn tồn tại.
- `RedisClient.connected` không còn thành `False` vì một lệnh sai (`WRONGTYPE`);
  chỉ lỗi kết nối mới tính.

### Bỏ

- **`fam module --gateway-only`, `--consumer`, `--consumer-only`.** Dùng
  `--gateway` và `--rabbitmq`: chúng tự tạo module nếu chưa có, thêm vào nếu đã
  có. Gõ cờ cũ sẽ báo lỗi kèm cờ thay thế.

## [0.4.1] — 2026-12-02

### Sửa

- **Task nền tạo trong request làm rò connection và mất lệnh ghi.**
  `asyncio.create_task` sao chép contextvars, nên task tạo trong một HTTP
  request vẫn thấy request scope của nó sau khi request đã đóng. Thao tác
  database trong task lấy lại `SqlUnitOfWork` đã kết thúc, mở một connection +
  transaction mới mà không ai commit hay đóng: lệnh ghi mất, log có dòng
  `The garbage collector is trying to clean up non-checked-in connection`.
  Giờ request đóng thì scope được đánh dấu đã đóng; provider có
  `on_request_end` (UnitOfWork) không còn resolve được từ đó, nên database tự
  chuyển sang nhánh ngoài request (mỗi thao tác tự commit), giống `@worker`.
  Provider khác (`Principal`...) vẫn đọc được như trước.

## [0.4.0] — 2026-08-28

### Thêm

- **`id: int` — khoá chính là số tự tăng.** Khai `id: int = 0` thay cho
  `id: str` là database phát số; `id: str` vẫn là UUID khung sinh, không đổi gì.

  ```python
  @entity()
  @dataclass(slots=True)
  class Camera(Entity):
      id: int = 0                    # 0 = "chưa có"

  cam = await repo.save(Camera(name="Cổng chính"))
  print(cam.id)                      # 1
  ```

  `SERIAL` trên Postgres, `INTEGER PRIMARY KEY AUTOINCREMENT` trên SQLite, bộ
  đếm `_fam_counters` (`$inc`, nguyên tử) trên MongoDB, bộ đếm trong bộ nhớ ở
  `memory`. `get` / `update` / `delete` nhận cả chuỗi lẫn số.

  Ba chỗ phải bắt để bốn backend cư xử như nhau:

  - SQLite mặc định cấp `max(rowid) + 1`, nên xoá bản ghi cuối bảng rồi ghi tiếp
    là số cũ QUAY LẠI (đo được: `1, 2`, xoá `2`, ghi ra `2`). Bảng có id số nay
    được tạo với `AUTOINCREMENT`.
  - MongoDB: bản ghi MỚI dùng `insert_one` thay cho `replace_one(upsert=True)`.
    Bộ đếm lệch — vì có ai đó gán id tay — nay cho **409** chứ không lặng lẽ đè
    lên document của người khác.
  - Câu `INSERT` bỏ hẳn cột `id` thay vì gửi `0` xuống.

  Nhớ đổi `<tên>_id: str` thành `int` ở controller và service, nếu không FastAPI
  nhận `"12"` (chuỗi) và bạn được 404 khó hiểu. `fam module` ghi sẵn lời nhắc
  này ngay cạnh trường `id`.

- **`column(length=50)` và `column(text=True)`** — đặt độ dài cột chữ, hoặc đổi
  sang `TEXT`. Tương đương `@Column({length})` / `@Column({type: 'text'})` của
  TypeORM:

  ```python
  code: str = field(default="", metadata=column(length=50))     # VARCHAR(50)
  note: str = field(default="", metadata=column(text=True))     # TEXT
  ```

  Độ dài được kiểm **ở tầng khung**, trước khi câu lệnh xuống database, và cho
  **400** kèm câu nói rõ chỗ sai. Vì sao không giao hết cho database: đo được,
  ghi 60 ký tự vào `VARCHAR(50)` thì SQLite nhận bình thường, Postgres ném
  `StringDataRightTruncation`, MongoDB không có khái niệm độ dài — tức là chạy
  được lúc dev và đổ lúc chạy thật. Chặn ở cả `save()`, `update()` và
  `update_where()`; Enum đếm theo `.value`.

  Gộp với khoá ngoại trên cùng một cột bằng `|`:
  `field(metadata=reference(Camera) | column(length=36))`.

  Soi schema (`schema_mode="sync"`) nay kêu cả khi lệch độ dài
  (`cameras.code: VARCHAR(8) -> VARCHAR(64)`), nhưng chỉ khi entity CÓ khai —
  bảng cũ có `VARCHAR(50)` mà entity để `str` trơn thì không bị kêu oan.

- **`repo.update(id, changes)` và `repo.update_where(dieu_kien, changes)`** —
  sửa thẳng dưới database, không phải đọc bản ghi về trước. Thay vòng ba bước
  `get` -> sửa -> `save` bằng một câu lệnh:

  ```python
  cam = await cameras.update("cam-01", status="offline")            # -> bản ghi đã sửa
  n = await cameras.update_where({"zone": "Tầng 1"}, status="off")  # -> số dòng khớp
  ```

  Cùng cặp với `delete` / `delete_where`. `update` trả về **chính bản ghi đã
  sửa** (`None` nếu không có id đó) và chỉ tốn **một** câu lệnh — đo được: 1 câu
  so với 2 của `get` + `save` — nhờ `UPDATE ... RETURNING *` (SQL) và
  `find_one_and_update` (Mongo). Bản trả về đọc từ database sau khi ghi, không
  phải bản trong bộ nhớ.

  `update_where` trả **số dòng khớp** chứ không trả dữ liệu, cố ý: một câu lệnh
  có thể khớp hàng trăm nghìn dòng.

  Giá trị truyền bằng dict, kwargs, hay **thẳng DTO của PATCH**:

  ```python
  async def update(self, camera_id: str, payload: CameraUpdate) -> int:
      return await self._repo.update(camera_id, payload)
  ```

  DTO đọc bằng `exclude_unset=True`, y như `apply_changes`: chỉ field client
  THỰC SỰ gửi mới được ghi. `model_dump()` trần sẽ ghi `None` đè lên mọi cột
  không gửi. Truyền entity thì bị từ chối, kèm lời chỉ đường sang `save(obj)`.
  Trả về **số dòng khớp**.

- `fam module` sinh gợi ý `update_<tên>` theo API mới — `repo.update(id, payload)`
  thay cho vòng `get` -> `apply_changes` -> `save`. Có test chép-dán-chạy-thật:
  bỏ chú thích cả năm gợi ý, thêm một trường như bộ sinh dặn, rồi gọi qua HTTP.
  Thứ tự tham số lấy đúng của TypeORM (`repo.update(criteria, partialEntity)`).

  `updated_at` tự đóng dấu như `save()`. Ràng buộc vẫn được áp trên cả ba
  backend: khoá ngoại trỏ tới cha không tồn tại, hay làm trùng cột `unique`,
  đều bị từ chối.

  Ba thứ bị chặn có chủ đích: đổi `id` (khoá ngoại của bảng khác đang trỏ vào),
  `where` rỗng (gần như luôn là biến rỗng do lỗi lập trình — cố ý sửa cả bảng
  thì nói rõ bằng `match=lambda _: True`), và cột không có thật (gõ sai mà im
  lặng bỏ qua thì câu lệnh báo "đã sửa N dòng" nhưng không sửa gì).

  Trên MongoDB đếm bằng `matched_count` chứ không phải `modified_count`: ghi
  đúng giá trị đang có thì Mongo coi là không sửa gì và trả 0, trong khi SQL vẫn
  đếm dòng đã khớp. Đo trên Mongo thật để chắc: `matched=1, modified=0`.

### Sửa

- **Trường `X | None` sinh ra cột `VARCHAR`.** `int | None` không phải một
  `type`, nên mọi phép `is datetime` / `issubclass(..., Enum)` đều trượt và cột
  rơi vào nhánh mặc định. Đo được với `port: int | None`: `memory` đọc về `8080`,
  SQLite đọc về `'8080'` (chuỗi), Postgres ném `DataError` NGAY LÚC GHI.
  `datetime | None` mất luôn múi giờ, `Enum | None` không được ép lại thành
  Enum. Nay `X | None` cho ra đúng cột của `X`, chỉ khác là nhận `NULL`.

  **Nâng cấp:** bảng tạo bằng bản ≤ 0.3.1 có cột `VARCHAR` cho những trường ấy,
  nên `schema_mode="sync"` sẽ cảnh báo `VARCHAR -> INTEGER`. Đổi cột bằng
  migration; bảng SQLite cũ vẫn đọc ghi được, còn Postgres thì trước đây ném lỗi
  ngay lúc ghi nên gần như chắc chắn chưa có dữ liệu kiểu đó.

- `update` / `update_where` nhận id số, không còn chặn "phải là chuỗi".

- Bảng test chạy trên Postgres nay mang hậu tố ngẫu nhiên và tự xoá sau khi
  chạy. Trước đó `test_drivers` dùng bảng `users` của app mẫu và gọi
  `delete_where()` không điều kiện — trỏ `TEST_POSTGRES_DSN` vào một database
  đang dùng là xoá sạch bảng `users` của dự án khác.

- Bỏ hai file rác lọt vào gói: `ebsocket.md#...#`.

## [0.3.1] — 2026-08-27

### Sửa

- **Worker ghi database không được commit.** `contextvars` được sao chép khi tạo
  Task/Thread, nên `@worker` sinh ra từ trong một HTTP request — hoặc từ
  `@interval`/`@job`, vốn cũng mở request scope — thừa hưởng đúng store của
  request đó. Mà `SqlUnitOfWork` là provider request-scoped: nó mở transaction
  rồi chỉ commit ở `on_request_end`. Worker sống lâu hơn request nên transaction
  ấy không bao giờ được commit.

  Kiểu hỏng này im lặng đến khó chịu:

  ```python
  print("Deleted:", await repo.delete(row.id))   # -> True
  ```

  `True` là đúng — DELETE khớp một dòng, và câu SELECT ngay sau cũng thấy dữ
  liệu mới vì cùng một connection. Chỉ có điều trên đĩa không đổi gì, và tắt app
  là mất sạch.

  Nay worker được cắt khỏi request scope thừa hưởng (`detach_request_scope`),
  nên mỗi thao tác tự commit như docs vẫn mô tả. Gộp nhiều lệnh ghi thì bọc
  `async with db.transaction():` — vẫn dùng được trong `ctx.run`.

  Hệ quả có thể thấy: `container.resolve(<provider Scope.REQUEST>)` trong worker
  giờ báo lỗi thay vì trả về một instance mồ côi. Đó là cố ý.

## [0.3.0] — 2026-08-27

Bản này thêm **query builder** (JOIN, khoá ngoại, transaction, dữ liệu lồng
nhau), **việc chạy nền** (`@worker`, `@interval`, `@cron`, `@job`, `@on_event`),
**RPC gửi-rồi-chờ-trả-lời** cho cả bốn hạ tầng, và **provider cắm được**.

Nâng cấp từ 0.2.x cần sửa ba chỗ, xem mục "Thay đổi phá vỡ" ở cuối.

### Thêm

- **Provider cắm được** — chọn bản hiện thực bằng TÊN lúc chạy, thứ mà container
  (tra theo kiểu) không làm được: cổng thanh toán lấy từ cột trong đơn hàng, nhà
  mạng SMS lấy từ cấu hình, hãng camera lấy từ bản ghi thiết bị.

  Dùng đúng khuôn `Repository[User]` — service khai **năng lực** nó cần:

  ```python
  def __init__(self, payments: Providers[PaymentGateway]) -> None: ...

  cong = self._payments.get(don.cong_thanh_toan)   # -> PaymentGateway
  ```

  Thêm bản hiện thực mới = thả một file mang `@provider("tên")` vào
  `src/providers/<họ>/`. Không sửa service, không sửa `main.py`.

  `get()` trả 404 nếu không có tên, **501** nếu có tên nhưng thiếu năng lực —
  Hik không mở được cửa thì đó không phải bug của server. `names()` chỉ liệt kê
  provider làm được việc của sổ đó. Xem `docs/providers.md`, trong đó có mục
  "Viết năng lực cho dễ bảo trì": khi nào tách `capabilities.py` thành package,
  và ba nguyên tắc đặt tên / chia nhỏ interface.

- **`fam provider <họ> <tên>`** — sinh khung. Lần đầu dựng cả họ; lần sau đọc
  `capabilities.py` rồi sinh sẵn stub đúng chữ ký các method cần viết.

- **`container.build(cls, key=..., scope=...)`** — dựng một lớp có nối phụ thuộc
  mà KHÔNG đăng ký vào sổ toàn cục. Cần cho provider: sổ toàn cục tra theo tên
  class, trong khi hai họ có quyền cùng có một `OryzaProvider`.

### Thay đổi

- `fam p` giờ **nhập nhằng** giữa `publish` và `provider` nên `fam` hỏi lại. Viết
  tắt mới: `fam pu` cho publish, `fam pr` cho provider.
- `create_app()` và `src/main.py` sinh sẵn gọi `register_providers()` trước khi
  dựng route. Không có `src/providers/` thì bỏ qua, không lỗi.

### Thêm — query builder

- **`repo.query()`** sinh SQL thật: `join` / `left_join` / `right_join` /
  `outer_join`, `where` nối tiếp là AND còn `or_where` mở nhánh OR, `group_by` +
  `having`, `limit` / `offset` / `distinct`. Xem câu sinh ra bằng `.sql()`.
- **Toán tử thường trên cột**: `Camera.score >= 0.9` thay cho `score__gte=0.9`,
  nhờ `class Camera(Entity)`. Bảy toán tử không có ký hiệu (`like`, `ilike`,
  `in_`, `not_in`, `is_null`, `is_not_null`, `between`) có cả ở dạng method của
  builder — `query().like(...)` — để IDE gợi ý được.
- **Khoá ngoại**: `field(metadata=reference(Camera, on_delete="CASCADE"))`, đủ
  bốn hành vi `CASCADE` / `SET NULL` / `SET DEFAULT` / `RESTRICT`. Áp bởi chính
  database với SQL; khung tự áp cho `memory` và `mongodb` để ba backend cùng
  kết quả.
- **Transaction**: `async with db.transaction() as tx:` — khối lồng nhau thành
  SAVEPOINT, `await tx.rollback()` huỷ mà không phải ném lỗi. HTTP handler đã
  nằm sẵn trong một transaction của cả request.
- **Dữ liệu lồng nhau**: `include(X)` khai X trả về những cột nào,
  `nest_under(A, B, C)` khai thứ tự lồng từ NGOÀI vào TRONG. Mỗi mức đúng một
  câu lệnh, không phải một câu cho mỗi dòng.
- **`select(...)`** gộp cả `fields=` / `exclude=` / `rename=` / `add=`.
- **MongoDB** chạy được phần lớn builder (`docs/mongodb.md` liệt kê cái không có:
  JOIN, `group_by`, `distinct`, transaction).
- **Chặn injection ở tầng dùng chung**: giá trị mang toán tử (`{"$ne": ""}` —
  qua được cửa đăng nhập trên Mongo), khoá `$where` chạy JavaScript, và tên cột
  không có thật (SQL trước đây âm thầm bỏ điều kiện, trả về cả bảng).
- **Soi khoá ngoại lúc khởi động** (`db.foreign_keys_stale`): thêm
  `reference(...)` vào entity đã chạy rồi thì database không biết — cascade
  dừng giữa chừng, cháu ở lại thành mồ côi, không lỗi không cảnh báo.

### Thêm — việc chạy nền

- `@worker` (vòng lặp sống mãi, N bản, mỗi bản một tham số), `@interval` /
  `@cron` / `@timeout` (theo lịch), `@job` (hàng đợi trong tiến trình),
  `@on_event` + `EventBus` (fanout trong tiến trình). Cả bốn nhận `thread=True`
  cho hàm chặn, và `ctx: WorkerContext` để dừng đúng cách.
- Khoá `flock` / Redis để nhiều worker không cùng chạy một việc định kỳ.

### Thêm — RPC và hạ tầng

- **`emit` / `send` + `@*_responder`** cho RabbitMQ, Redis, MQTT, Kafka — khuôn
  tin tương thích `@nestjs/microservices`, đã chạy đối chứng hai chiều với
  NestJS 11.2.1.
- RabbitMQ: đủ 5 kiểu exchange, 3 dạng hạn dùng (TTL), `emit_many`.
- SQLite: mặc định WAL + `synchronous=NORMAL` — đo được nhanh gấp 20 lần
  (68 → 1.269 ghi/s) mà vẫn không hỏng file khi mất điện.

### Thêm — CLI

- **`fam install` ghi nhớ thành phần vào `requirements.txt`**
  (`fastapi-modular[redis,sqlite]>=0.3.0`), để người clone repo về chỉ cần
  `pip install -r requirements.txt`. `fam init` sinh sẵn file này. Dự án dùng
  `pyproject.toml` đã khai fastapi-modular thì sửa ngay dòng đó. `fam install
  dev` đi vào `requirements-dev.txt`.
- `fam module` sinh entity kế thừa `Entity`.

### Sửa

- **Controller viết `def` thường** nổ `TypeError: object dict can't be used in
  'await' expression`. Khung bọc mọi method thành endpoint async rồi await
  thẳng, nên mất luôn luật của FastAPI: `def` phải chạy ở thread pool. Guard
  đồng bộ cũng nổ y hệt. Đo lại sau khi sửa: 4 request chặn 0,3s xong trong
  0,31s.
- **`fam install` chạy trước `fam init`** chỉ ghi khối database vào `.env`,
  thiếu sạch `APP_NAME` / `APP_ENV` / `APP_DEBUG` / `APP_HOST` / `APP_PORT` —
  app chạy bằng toàn giá trị mặc định, im lặng.
- **Lọc bằng `Enum` thường** (không phải `StrEnum`) chạy trên `memory` nhưng nổ
  trên sqlite lẫn mongo. Chiều ngược lại cũng lệch: lọc bằng chuỗi `.value` thì
  SQL khớp còn memory trượt.
- **`nest_under` + sắp theo cột của một lớp**: sqlite ném lỗi, memory và mongo
  lặng lẽ bỏ qua.
- **Lồng ba tầng từ repo trong cùng**: `include(Camera)` ném lỗi dù chuỗi
  `nest_under` nối được qua bảng giữa.
- **`include(X, name=...)`** bị bỏ qua khi X nằm trong chuỗi `nest_under`.
- **Hai transaction `memory` đồng thời**: task rollback cuốn luôn bản ghi task
  khác vừa commit.
- **MongoDB cho ghi con trỏ tới cha không tồn tại**, trong khi SQL và memory từ
  chối 409.
- `Ctrl+C` không thoát được khi có worker đang chạy; `@worker(thread=True)` mượn
  pool dùng chung của event loop nên làm treo cả tiến trình.

### Thay đổi phá vỡ

| 0.2.x | 0.3.0 |
|---|---|
| `.order_by("score")` | `.order_by_desc("score")` / `.order_by_asc("score")` — chiều nằm trong TÊN HÀM |
| `.fields([...])` · `.exclude([...])` | `.select(fields=[...], exclude=[...])` |
| `fam p` | nhập nhằng — `fam pu` (publish) hoặc `fam pr` (provider) |

Định danh trong thư viện đổi hết sang tiếng Anh; nếu bạn import hàm `_private`
nào của khung thì kiểm lại tên. API công khai không đổi.

## [0.2.1] — 2026-08-22

### Thay đổi

- Tác giả và chủ bản quyền: Oryza <developer@oryza.vn> -> quanglinh
  <hackcoquanglinh2000@gmail.com>, ở cả `pyproject.toml` lẫn `LICENSE`.
- README tách làm hai bản song ngữ: `README.md` (tiếng Anh, là bản hiện trên
  PyPI) và `README.vi.md` (tiếng Việt). Hai bản giữ cùng thứ tự mục.
- Metadata PyPI viết lại cho tìm kiếm: summary sang tiếng Anh, keywords từ 9 lên
  39 từ, thêm 7 classifier.

### Tài liệu

- Viết lại `docs/websocket.md` theo hướng làm-theo thay vì tra-cứu: đưa "bốn
  việc client bắt buộc phải làm" lên đầu trang, thêm client tối thiểu 30 dòng
  chạy được ngay, giải thích cơ chế nhịp tim bằng sơ đồ thời gian, và thêm mục
  tra sự cố theo triệu chứng.

## [0.2.0] — 2026-08-22

**Đổi tên toàn bộ.** Tên `pymodular` bị PyPI từ chối vì trùng với project
`py-modular` đã có, nên cả dự án đổi sang `fastapi-modular` cho thống nhất từ
PyPI, GitHub, thư mục nguồn cho tới tên lệnh.

### Phá vỡ

- Gói trên PyPI: `pymodular` -> **`fastapi-modular`**.
- Tên import: `import pymodular` -> **`import fastapi_modular`** (gạch dưới,
  vì gạch ngang không hợp lệ trong tên module Python).
- Lệnh CLI: `pymodular` / `pym` -> **`fastapi-modular` / `fam`**.
- Thư mục nguồn `pymodular/` -> `fastapi_modular/`.
- `APP_NAME` mặc định: `pymodular` -> `fastapi-modular`.
- `APP_KAFKA__CLIENT_ID` mặc định: `pymodular` -> `fastapi-modular`.

Nâng cấp từ 0.1.0: gỡ gói cũ (`pip uninstall pymodular`), cài
`pip install fastapi-modular`, rồi đổi mọi `pymodular` trong import thành
`fastapi_modular` và mọi lệnh `pym` thành `fam`.

### Sửa

- `fam lint` không tham số trỏ vào thư mục `app` không tồn tại nên lỗi ngay;
  mặc định đổi thành `src`, đúng thứ `fam init` sinh ra.
- `fam migrate-create` trong docs/migrations.md không phải lệnh có thật; lệnh
  đúng là `fam migrate create`.
- Link trong README đổi sang URL tuyệt đối: README là trang hiển thị trên PyPI,
  ở đó link tương đối `docs/...` phân giải sai và trả 404.
- Job đóng gói trong CI không bao giờ xanh được: import sai đường dẫn
  (`src.api.main`) và liệt kê route bằng `r.path`, hỏng từ FastAPI 0.141.

## [0.1.0] — 2026-08-21

Bản đầu tiên. Cần **Python 3.10 trở lên**.

### Có gì

- **Kiến trúc module kiểu NestJS**: DI container (`@injectable`, `Lazy[...]`,
  `Scope.REQUEST`), controller dạng class (`@controller`, `@get`/`@post`/...),
  tự quét module — thêm thư mục là có route, không phải đăng ký ở đâu cả.
- **Repository dùng chung cho 4 backend**: memory, SQLite, PostgreSQL, MongoDB.
  Đổi backend không phải sửa service. Kèm circuit breaker và hạn thời gian.
- **WebSocket**: `@gateway` / `@subscribe`, phòng, gửi thẳng tới một người,
  nhịp tim, giới hạn tần suất, adapter Redis để phát tin xuyên worker.
- **Bốn lớp hạ tầng tuỳ chọn, cùng một khuôn**: RabbitMQ, Redis, MQTT, Kafka.
  Mặc định TẮT; thư viện chỉ được import khi bật. Tất cả tự nối lại.
- **CLI** `fastapi-modular`, gõ tắt là `fam`: `init` (dựng dự án ngay trong thư mục
  hiện tại) · `new` · `dev` / `run` · `module` · `env` · `info` · `migrate` ·
  `test` / `lint`. `init` không bao giờ ghi đè file đã có.
- **Tài liệu tiếng Việt** trong `docs/`, viết theo lối tra cứu: mỗi hàm nói rõ
  truyền gì, không truyền thì mặc định là gì.
