# API 风格模板

这是 `.claude/api-style.md` 的参考模板。style-learner 代理会按照此结构生成文件。

## 必需章节

### 1. 概述

必须包含：
- 语言和框架
- HTTP 客户端描述（使用什么库，如何封装）
- HTTP 客户端的精确导入路径或注入模式
- 是否存在模型/类���层（以及位置）
- 代码来源（手写或由特定工具生成）

### 2. 文件组织

必须包含：
- API 目录路径（相对于项目根目录）
- 结构模式（领域文件夹、扁平、混合、生成文件夹）
- 文件命名��定及真实示例
- 每个文件包含多少端点（一个或多个，按领域分组）
- 辅助文件：barrel 文件、路由文件、类型契约文件、DI 模块，或无

### 3. 请求配置结构

展示 HTTP 客户端接受的完整配置对象或方法签名，包括项目中使用的所有键/注解。这为生成器提供了可遵循的模式。

### 4. 端点示例

必须包含 3-4 个从项目中逐字复制的真实代码示例���每个示例应展示不同的模式（POST、GET、特殊模式如上传）。每个示例必须包含源文件路径。

### 5. 类型定义示例（条件性）

仅在项目定义了请求/响应类型时包含。展示 2-3 个代表性类型及其命名约定和文件位置。如果项目未定义类型，需明确说明。

### 6. 实例导出模式（条件性）

仅在项目使用基于类的 API 或依赖注入时包含。展示实例如何创建、导出或注入。

### 7. 备注

代码生成器应了解的任何特殊模式、选项或约定（注释风格、自定义选项、认证处理、URL 前缀、响应信封结构等）。

---

以下是两个完整��例，展示两种典型的风格���案。其他语言/框架的风格档案结构相同，只是内容不同。

## 示例 1：JavaScript 项目（无类型，手写）

```markdown
# 项目数据层风格

## 概述
- 语言：JavaScript
- 框架：Vue 2
- HTTP 客户端：axios 封装，带拦截器（认证令牌、错误处理）
- Import 路径：`import request from '@/utils/request'`
- Model/类型层：无
- 代码来源：手写

## 文件组织
- API 目录：`src/api/`
- 结构：混合 — 部分扁平文件（`login.js`、`common.js`）和领域子目录（`mediaLibrary/`、`account/`）
- 文件命名：camelCase（例如 `videoList.js`、`mediaTag.js`）
- 每文件接口数：多个，按领域分组（例如所有媒体标签 CRUD 在一个文��中）
- 辅助文件：无

## 请求配置结构
```js
request({
  url: '/api/web/mediafile/search',
  method: 'post',           // 或 'get'
  data,                      // POST body
  params,                    // GET 查询参数（GET 时代替 data）
  filterParam: true,         // 可选：去除 data 中的 null/空值
  headers: { 'Content-Type': 'multipart/form-data' },  // 可选：上传用
  cancelToken: source.token, // 可选：可取消请求
  timeout: 0                 // 可选：覆盖默认超时
})
```

## 端点示例

### 示例 1：标准 POST
```js
import request from '@/utils/request'

// 删除视频
export function mediaDel (data) {
    return request({
        url: '/api/web/mediafile/del',
        method: 'post',
        data
    })
}
```
来源：`src/api/mediaLibrary/videoList.js`

### 示例 2：带 filterParam 的 POST
```js
// 请求标签列表
export function mediatagList (data) {
    return request({
        url: '/file/web/mediatag/list',
        method: 'post',
        filterParam: true,
        data
    })
}
```
来源：`src/api/mediaLibrary/mediaTag.js`

### 示例 3：带查询参数的 GET
```js
export function mediaSearchV2(params) {
  return request({
    url: '/api/web/admin/mediaResource/list',
    method: 'get',
    params
  })
}
```
来源：`src/api/mediaLibrary/videoList.js`

### 示例 4：带 multipart 的文件上传
```js
export function upLoadFile(data, source) {
  const config = {
    url: '/api/web/file/uploadImg',
    method: 'post',
    headers: { 'Content-Type': 'multipart/form-data' },
    data,
    timeout: 0
  }
  if (source && source.token) {
    config.cancelToken = source.token
  }
  return request(config)
}
```
来源：`src/api/common.js`

## 备注
- 每个函数上方用中文注释描述用途（例如 `// 删除视频`）
- 大多数接口用 POST；GET 偶尔用于列表/搜索查询
- `filterParam: true` 是自定义配置选项，由 axios 拦截器处理，去除 null/空值
- 认证令牌由请求拦���器自动注入
- 无 PUT 或 DELETE 方法；所有变更通过 POST
- URL 前缀不统一：大多数用 `/api/web/`，部分旧接口用 `/file/web/`
```

## 示例 2：Dart/Flutter 项目（Dio，手写）

```markdown
# 项目数据层风格

## 概述
- 语言：Dart
- 框架：Flutter
- HTTP 客户端：Dio 封装，带拦截器（认证令牌、错误处理、日志）
- Import 路径：`import 'package:myapp/core/network/api_client.dart';`
- Model/类型层：有 — `@JsonSerializable()` 类位于 `lib/data/models/`
- 代码来源：手写

## 文件组织
- API 目录：`lib/data/remote/`
- 结构：领域子目录（`user/`、`media/`、`order/`）
- 文件���名：snake_case（例如 `user_api.dart`、`media_api.dart`）
- 每文件接口数：多个，按领域分组
- 辅助文件：`lib/core/network/api_client.dart`（Dio 单例）、`lib/data/models/`（模型类）

## 请求配置结构
```dart
final response = await _dio.post<Map<String, dynamic>>(
  '/api/web/media/add',
  data: request.toJson(),
  queryParameters: {'page': 1},           // 可选：GET 参数
  options: Options(
    headers: {'Content-Type': 'multipart/form-data'},  // 可选：上传用
  ),
  cancelToken: cancelToken,                // 可选
);
```

## 端点示例

### 示例 1：标准 POST
```dart
import 'package:myapp/core/network/api_client.dart';
import 'package:myapp/data/models/media/media_add_request.dart';
import 'package:myapp/data/models/media/media_add_response.dart';

/// 添加媒体
Future<MediaAddResponse> mediaAdd(MediaAddRequest request) async {
  final response = await apiClient.dio.post<Map<String, dynamic>>(
    '/api/web/media/add',
    data: request.toJson(),
  );
  return MediaAddResponse.fromJson(response.data!);
}
```
来源：`lib/data/remote/media/media_api.dart`

### 示例 2：带查询参数的 GET
```dart
/// 媒体搜索
Future<MediaListResponse> mediaSearch({
  required int page,
  required int pageSize,
  String? keyword,
}) async {
  final response = await apiClient.dio.get<Map<String, dynamic>>(
    '/api/web/media/search',
    queryParameters: {
      'page': page,
      'pageSize': pageSize,
      if (keyword != null) 'keyword': keyword,
    },
  );
  return MediaListResponse.fromJson(response.data!);
}
```
来源：`lib/data/remote/media/media_api.dart`

### 示例 3：文件上传
```dart
/// 上传图片
Future<UploadResponse> uploadImage(File file) async {
  final formData = FormData.fromMap({
    'file': await MultipartFile.fromFile(file.path),
  });
  final response = await apiClient.dio.post<Map<String, dynamic>>(
    '/api/web/file/upload',
    data: formData,
  );
  return UploadResponse.fromJson(response.data!);
}
```
来源：`lib/data/remote/common/upload_api.dart`

## 类型定义示例
```dart
import 'package:json_annotation/json_annotation.dart';

part 'media_add_request.g.dart';

@JsonSerializable()
class MediaAddRequest {
  final String title;
  final String url;
  final int? type;

  MediaAddRequest({required this.title, required this.url, this.type});

  factory MediaAddRequest.fromJson(Map<String, dynamic> json) =>
      _$MediaAddRequestFromJson(json);
  Map<String, dynamic> toJson() => _$MediaAddRequestToJson(this);
}
```
来源：`lib/data/models/media/media_add_request.dart`

## 备注
- 每个函数上方用中文 `///` 文档注释描述用途
- 模型使用 `@JsonSerializable()` + `json_serializable` + `build_runner` 进行序列化
- 生成文件扩展名为 `*.g.dart`，由 `build_runner` 管理
- 新增模型后需运行：`flutter pub run build_runner build`
- Dio 拦截器处理认证令牌注入和错误提示
- 响��信封：`{ code, data, msg }`
```
