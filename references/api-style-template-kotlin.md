# API 风格模板（Kotlin + JS 版）

这是 `.claude/api-style.md` 的参考模板。style-learner 代理会按照此结构生成文件。

此版本包含 JavaScript 和 Kotlin/Android 两个示例，覆盖函数风格和注解接口风格两种主要范式。

## 必需章节

### 1. 概述

必须包含：
- 语言和框架
- HTTP 客户端描述（使用什么库，如何封装）
- HTTP 客户端的精确导入路径或注入模式
- 是否存在模型/类型层（以及位置）
- 代码来源（手写或由特定工具生成）

### 2. 文件组织

必须包含：
- API 目录路径（相对于项目根目录）
- 结构模式（领域文件夹、扁平、混合、生成文件夹）
- 文件命名约定及真实示例
- 每个文件包含多少端点
- 辅助文件

### 3. 请求配置结构

展示 HTTP 客户端接受的完整配置对象或方法签名。

### 4. 端点示例

3-4 个从项目中逐字复制的真实代码示例，每个示例包含源文件路径。

### 5. 类型定义示例（条件性）

仅在项目定义了请求/响应类型时包含。

### 6. 实例导出模式（条件性）

仅在项目使用基于类的 API 或依赖注入时包含。

### 7. 备注

代码生成器应了解的任何特殊模式、选项或约定。

---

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
- 每文件接口数：多个，按领域分组
- 辅助文件：无

## 请求配置结构
```js
request({
  url: '/api/web/mediafile/search',
  method: 'post',
  data,
  params,
  filterParam: true,
  headers: { 'Content-Type': 'multipart/form-data' },
  cancelToken: source.token,
  timeout: 0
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

## 备注
- 每个函数上方用中文注释描述用途
- 大多数接口用 POST；GET 偶尔用于列表/搜索查询
- `filterParam: true` 去除 null/空值
- 认证令牌由拦截器自动注入
```

## 示例 2：Kotlin/Android 项目（Retrofit 注解接口）

```markdown
# 项目数据层风格

## 概述
- 语言：Kotlin
- 框架：Android (Jetpack)
- HTTP 客户端：Retrofit + OkHttp，带拦截器
- Import 路径：`import com.example.data.remote.ApiService`
- Model/类型层：有 — `data class` 位于 `com.example.data.model/`
- 代码来源：手写

## 文件组织
- API 目录：`app/src/main/java/com/example/data/remote/`
- 结构：扁平 — 每个领域一个接口文件（`UserApi.kt`、`MediaApi.kt`）
- 文件命名：PascalCase + `Api` 后缀（例如 `MediaApi.kt`、`UserApi.kt`）
- 每文件接口数：多个方法，按领域分组
- 辅助文件：
  - `NetworkModule.kt` — Hilt/Dagger 模块，提供 Retrofit 和 OkHttpClient
  - `com/example/data/model/` — 请求/响应 data class

## 请求配置结构
```kotlin
// Retrofit 接口 — 无显式配置对象。
// 每个方法用注解定义 HTTP 细节：
@POST("/api/web/media/add")
suspend fun mediaAdd(@Body request: MediaAddRequest): ApiResponse<MediaAddResult>

@GET("/api/web/media/search")
suspend fun mediaSearch(
    @Query("page") page: Int,
    @Query("pageSize") pageSize: Int,
    @Query("keyword") keyword: String? = null,
): ApiResponse<MediaListResult>

@Multipart
@POST("/api/web/file/upload")
suspend fun uploadImage(@Part file: MultipartBody.Part): ApiResponse<UploadResult>
```

## 端点示例

### 示例 1：带 @Body 的 POST
```kotlin
@POST("/api/web/media/add")
suspend fun mediaAdd(@Body request: MediaAddRequest): ApiResponse<MediaAddResult>
```
来源：`app/src/main/java/com/example/data/remote/MediaApi.kt`

### 示例 2：带 @Query 的 GET
```kotlin
@GET("/api/web/media/search")
suspend fun mediaSearch(
    @Query("page") page: Int,
    @Query("pageSize") pageSize: Int,
    @Query("keyword") keyword: String? = null,
): ApiResponse<MediaListResult>
```
来源：`app/src/main/java/com/example/data/remote/MediaApi.kt`

### 示例 3：Multipart 上传
```kotlin
@Multipart
@POST("/api/web/file/upload")
suspend fun uploadImage(@Part file: MultipartBody.Part): ApiResponse<UploadResult>
```
来源：`app/src/main/java/com/example/data/remote/MediaApi.kt`

## 类型定义示例
```kotlin
data class MediaAddRequest(
    val title: String,
    val url: String,
    val type: Int? = null,
)

data class MediaAddResult(
    val id: Int,
    val title: String,
    val url: String,
)

data class ApiResponse<T>(
    val code: Int,
    val data: T?,
    val msg: String?,
)
```
来源：`app/src/main/java/com/example/data/model/Media.kt`

## 实例导出模式
```kotlin
@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {
    @Provides
    @Singleton
    fun provideMediaApi(retrofit: Retrofit): MediaApi =
        retrofit.create(MediaApi::class.java)
}
```
来源：`app/src/main/java/com/example/di/NetworkModule.kt`

## 备注
- 所有 API 方法为 `suspend fun`，支持协程
- Retrofit 注解定义 HTTP 方法、路径和参数绑定
- `ApiResponse<T>` 是所有响应的通用信封
- 认证令牌通过 OkHttp Interceptor 在 NetworkModule 中注入
- 可空参数使用 `= null` 默认值
- 接口方法无注释或使用英文注释
```
