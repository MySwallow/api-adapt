#!/usr/bin/env python3
"""
fetch_api.py - 从 Swagger/OpenAPI JSON 中提取接口定义

api-adapt skill 的 Match 阶段执行工具。
支持精确路径、模糊搜索、模块批量提取，输出结构化的接口定义供 Generate 阶段使用。

用法:
  # 精确路径查询
  python fetch_api.py --file swagger.json --path /api/web/media/add

  # 模糊搜索（接口名、描述、路径均可匹配）
  python fetch_api.py --file swagger.json --search "签到配置"

  # 按模块搜索（tag 名称 或 URL 路径段）
  python fetch_api.py --file swagger.json --module "签到"
  python fetch_api.py --file swagger.json --module "checkin"

  # 列出所有接口（按 tag 分组）
  python fetch_api.py --file swagger.json --list

  # 按 tag 批量提取完整定义
  python fetch_api.py --file swagger.json --tag "账号" --detail

  # 从 URL 获取
  python fetch_api.py --url http://host/swagger/doc.json --search "媒体"

  # 搭配 LLM 关键词扩展（agent 生成 --terms）
  # "会员卡删除" → agent 扩展为: 会员卡,VIP卡,card | 删除,del,delete
  python fetch_api.py --file swagger.json --search "会员卡删除" --terms "会员卡,VIP卡,card|删除,del,delete"
"""

import argparse
import json
import sys
import urllib.request
from collections import defaultdict


def parse_terms(terms_str):
    """解析 --terms 传入的扩展关键词组

    格式: "组1词1,组1词2|组2词1,组2词2"
    - | 分隔组（组间 AND）
    - , 分隔同义词（组内 OR）

    例: "会员卡,VIP卡,card|删除,del,delete"
    返回: [["会员卡","vip卡","card"], ["删除","del","delete"]]
    """
    groups = []
    for part in terms_str.split("|"):
        terms = [t.strip().lower() for t in part.split(",") if t.strip()]
        if terms:
            groups.append(terms)
    return groups


# ─── 数据获取 ────────────────────────────────────────────────────────

def fetch_swagger(url=None, file=None):
    """获取 Swagger JSON"""
    if file:
        with open(file, "r", encoding="utf-8") as f:
            return json.load(f)
    if url:
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"[错误] 无法获取 Swagger 文档: {e}", file=sys.stderr)
            sys.exit(1)
    print("[错误] 请提供 --url 或 --file 参数", file=sys.stderr)
    sys.exit(1)


def detect_version(swagger):
    """检测 Swagger 版本"""
    if swagger.get("swagger", "").startswith("2"):
        return "2.0"
    if swagger.get("openapi", "").startswith("3"):
        return "3.x"
    return "unknown"


# ─── $ref 解析 ───────────────────────────────────────────────────────

def resolve_ref(swagger, ref):
    """解析 $ref，支持 Swagger 2.0 和 OpenAPI 3.x"""
    if not ref or not isinstance(ref, str):
        return {}
    # Swagger 2.0: #/definitions/Name
    # OpenAPI 3.x: #/components/schemas/Name
    parts = ref.lstrip("#/").split("/")
    node = swagger
    for part in parts:
        if isinstance(node, dict):
            node = node.get(part, {})
        else:
            return {}
    return node if isinstance(node, dict) else {}


def clean_type_name(name):
    """清理 Go 包前缀: proto.MediaPageReq → MediaPageReq"""
    if not name:
        return name
    # 去掉 #/definitions/ 或 #/components/schemas/ 前缀
    for prefix in ("#/definitions/", "#/components/schemas/"):
        if name.startswith(prefix):
            name = name[len(prefix):]
    # 去掉 Go 包名前缀（取最后一个 . 后面的部分）
    if "." in name:
        name = name.rsplit(".", 1)[-1]
    return name


# ─── Schema 展开 ─────────────────────────────────────────────────────

def expand_schema(swagger, schema, depth=0, visited=None):
    """递归展开 schema，支持 $ref / allOf / array / enum"""
    if visited is None:
        visited = set()
    if depth > 8:
        return {"__truncated__": True, "type": "...(嵌套过深)"}

    if not isinstance(schema, dict):
        return {}

    # ── $ref 解析 ──
    if "$ref" in schema:
        ref = schema["$ref"]
        if ref in visited:
            return {"__circular__": True, "type": f"(循环引用: {clean_type_name(ref)})"}
        visited = visited | {ref}
        resolved = resolve_ref(swagger, ref)
        if not resolved:
            return {"__broken_ref__": True, "type": f"(引用不存在: {ref})"}
        return expand_schema(swagger, resolved, depth + 1, visited)

    # ── allOf 合并 ──
    if "allOf" in schema:
        merged = {}
        desc = schema.get("description", "")
        for sub in schema["allOf"]:
            expanded = expand_schema(swagger, sub, depth + 1, visited)
            merged.update(expanded)
        # allOf 通常只有一个 $ref 加上 description，将 description 附加到结果
        if desc and merged and not merged.get("__description__"):
            merged["__description__"] = desc
        return merged

    # ── enum 类型 ──
    if "enum" in schema:
        return _expand_enum(schema)

    # ── array 类型 ──
    if schema.get("type") == "array" and "items" in schema:
        return _expand_array(swagger, schema, depth, visited)

    # ── object / properties ──
    if "properties" in schema:
        return _expand_properties(swagger, schema, depth, visited)

    # ── 基本类型（string/integer/number/boolean）──
    if "type" in schema:
        return _make_field_info(schema)

    return {}


def _expand_enum(schema):
    """提取枚举信息，包括 x-enum-comments / x-enum-varnames"""
    info = {
        "type": schema.get("type", "any"),
        "enum": schema.get("enum", []),
    }
    # Go swag 扩展
    comments = schema.get("x-enum-comments", {})
    varnames = schema.get("x-enum-varnames", [])
    descriptions = schema.get("x-enum-descriptions", [])

    if comments:
        info["enumComments"] = comments
    if varnames:
        info["enumVarnames"] = varnames
    if descriptions:
        info["enumDescriptions"] = descriptions

    desc = schema.get("description", "")
    if desc:
        info["description"] = desc
    return info


def _expand_array(swagger, schema, depth, visited):
    """展开数组类型"""
    items = schema["items"]
    if "$ref" in items:
        item_expanded = expand_schema(swagger, items, depth + 1, visited)
        return {
            "type": f"array<{clean_type_name(items['$ref'])}>",
            "description": schema.get("description", ""),
            "items": item_expanded,
        }
    if "allOf" in items:
        item_expanded = expand_schema(swagger, items, depth + 1, visited)
        return {
            "type": "array<object>",
            "description": schema.get("description", ""),
            "items": item_expanded,
        }
    return {
        "type": f"array<{items.get('type', 'any')}>",
        "description": schema.get("description", ""),
    }


def _expand_properties(swagger, schema, depth, visited):
    """展开 object 的 properties"""
    result = {}
    required_fields = set(schema.get("required", []))

    for name, field_schema in schema.get("properties", {}).items():
        is_required = name in required_fields

        # 带 allOf 的字段（Go swag 常见：description + $ref 组合）
        if "allOf" in field_schema:
            expanded = expand_schema(swagger, field_schema, depth + 1, visited)
            # 如果展开结果是一个 enum，直接作为字段
            if "enum" in expanded:
                expanded["required"] = is_required
                if not expanded.get("description"):
                    expanded["description"] = field_schema.get("description", "")
                result[name] = expanded
            else:
                # 展开结果是嵌套对象
                result[name] = {
                    "type": "object",
                    "required": is_required,
                    "description": field_schema.get("description", expanded.pop("__description__", "")),
                    "fields": expanded,
                }
            continue

        # $ref 引用
        if "$ref" in field_schema:
            ref_name = clean_type_name(field_schema["$ref"])
            expanded = expand_schema(swagger, field_schema, depth + 1, visited)
            if "enum" in expanded:
                expanded["required"] = is_required
                result[name] = expanded
            else:
                result[name] = {
                    "type": ref_name,
                    "required": is_required,
                    "description": field_schema.get("description", ""),
                    "fields": expanded,
                }
            continue

        # 数组
        if field_schema.get("type") == "array" and "items" in field_schema:
            items = field_schema["items"]
            if "$ref" in items:
                item_expanded = expand_schema(swagger, items, depth + 1, visited)
                result[name] = {
                    "type": f"array<{clean_type_name(items['$ref'])}>",
                    "required": is_required,
                    "description": field_schema.get("description", ""),
                    "items": item_expanded,
                }
            elif "allOf" in items:
                item_expanded = expand_schema(swagger, items, depth + 1, visited)
                result[name] = {
                    "type": "array<object>",
                    "required": is_required,
                    "description": field_schema.get("description", ""),
                    "items": item_expanded,
                }
            else:
                result[name] = {
                    "type": f"array<{items.get('type', 'any')}>",
                    "required": is_required,
                    "description": field_schema.get("description", ""),
                }
            continue

        # 基本类型
        result[name] = {
            "type": field_schema.get("type", "any"),
            "required": is_required,
            "description": field_schema.get("description", ""),
        }
        fmt = field_schema.get("format")
        if fmt:
            result[name]["format"] = fmt

    return result


def _make_field_info(schema):
    """从简单 schema 构造字段信息"""
    info = {"type": schema.get("type", "any")}
    desc = schema.get("description", "")
    if desc:
        info["description"] = desc
    fmt = schema.get("format")
    if fmt:
        info["format"] = fmt
    return info


# ─── 接口提取 ─────────────────────────────────────────────────────────

def extract_api_detail(swagger, path, method, info):
    """提取单个接口的完整结构化定义"""
    detail = {
        "path": path,
        "method": method.upper(),
        "summary": info.get("summary", ""),
        "description": info.get("description", ""),
        "tags": info.get("tags", []),
        "secure": bool(info.get("security")),
    }

    # 推导模块名
    segments = path.strip("/").split("/")
    if len(segments) >= 3:
        detail["module"] = segments[2]

    warnings = []

    # ── 参数 ──
    params = info.get("parameters", [])
    query_params = []
    body_ref = None
    body_fields = None
    form_params = []

    for param in params:
        loc = param.get("in", "")

        if loc == "body" and "schema" in param:
            # Swagger 2.0: body 参数
            schema = param["schema"]
            ref = schema.get("$ref", "")
            body_ref = ref
            body_fields = expand_schema(swagger, schema)

            if method.lower() == "get":
                warnings.append(f"GET 接口使用了 body 参数（非标准，Go swag 特有）")

        elif loc == "query":
            query_params.append({
                "name": param.get("name", ""),
                "type": param.get("type", "any"),
                "required": param.get("required", False),
                "description": param.get("description", ""),
            })

        elif loc == "formData":
            form_params.append({
                "name": param.get("name", ""),
                "type": param.get("type", "any"),
                "required": param.get("required", False),
                "description": param.get("description", ""),
            })

    # OpenAPI 3.x: requestBody（独立字段，不在 parameters 里）
    if not body_fields and "requestBody" in info:
        rb = info["requestBody"]
        content = rb.get("content", {})
        json_content = content.get("application/json", {})
        schema = json_content.get("schema", {})
        if schema:
            body_ref = schema.get("$ref", "")
            body_fields = expand_schema(swagger, schema)

    if body_fields:
        detail["requestBody"] = {
            "typeName": clean_type_name(body_ref) if body_ref else "",
            "originalRef": body_ref or "",
            "fields": body_fields,
        }
    if query_params:
        detail["queryParams"] = query_params
    if form_params:
        detail["formParams"] = form_params

    # ── 响应 ──
    resp_200 = info.get("responses", {}).get("200", {})

    # Swagger 2.0: responses.200.schema
    resp_schema = resp_200.get("schema", {})

    # OpenAPI 3.x: responses.200.content.application/json.schema
    if not resp_schema:
        resp_content = resp_200.get("content", {})
        resp_json = resp_content.get("application/json", {})
        resp_schema = resp_json.get("schema", {})

    if resp_schema:
        resp_ref = resp_schema.get("$ref", "")
        resp_fields = expand_schema(swagger, resp_schema)
        if resp_ref:
            detail["response"] = {
                "typeName": clean_type_name(resp_ref),
                "originalRef": resp_ref,
                "fields": resp_fields,
            }
        elif resp_schema.get("type") == "string":
            detail["response"] = {"typeName": "string", "fields": {}}
        elif resp_schema.get("type") == "array":
            detail["response"] = {
                "typeName": "array",
                "fields": expand_schema(swagger, resp_schema),
            }
        else:
            detail["response"] = {"typeName": "", "fields": resp_fields}

    if warnings:
        detail["warnings"] = warnings

    return detail


# ─── 搜索与匹配 ──────────────────────────────────────────────────────

def _build_search_text(path, method, info):
    """构造接口的可搜索文本"""
    parts = [
        path,
        info.get("summary", ""),
        info.get("description", ""),
        " ".join(info.get("tags", [])),
        method,
    ]
    return " ".join(parts).lower()


def search_apis(swagger, keyword, terms=None):
    """模糊搜索接口（匹配路径、summary、description、tags）

    Args:
        swagger: Swagger JSON
        keyword: 原始搜索词（简单子串匹配）
        terms: 扩展关键词组（由 agent 通过 LLM 生成，格式见 parse_terms）
               传入时忽略 keyword，用 terms 做分组匹配
    """
    if terms:
        groups = parse_terms(terms)
    else:
        groups = [[keyword.lower()]]

    results = []
    for path, methods in swagger.get("paths", {}).items():
        for method, info in methods.items():
            if method not in ("get", "post", "put", "delete", "patch"):
                continue
            text = _build_search_text(path, method, info)
            if _match_groups(text, groups):
                results.append((path, method, info))

    return results


def _match_groups(text, groups):
    """检查 text 是否匹配所有分组（AND），每组内任一词命中即可（OR）"""
    for group in groups:
        if not any(term in text for term in group):
            return False
    return True


def search_by_module(swagger, module_keyword, terms=None):
    """按模块搜索（匹配 tag 名称 或 URL 路径段）

    Args:
        swagger: Swagger JSON
        module_keyword: 模块关键词
        terms: 扩展关键词（由 agent 通过 LLM 生成），逗号分隔的同义词列表
               传入时与 module_keyword 合并搜索
    """
    all_terms = [module_keyword.lower()]
    if terms:
        all_terms += [t.strip().lower() for t in terms.split(",") if t.strip()]
    all_terms = list(dict.fromkeys(all_terms))  # 去重保序

    results = []
    matched_tags = set()

    for path, methods in swagger.get("paths", {}).items():
        for method, info in methods.items():
            if method not in ("get", "post", "put", "delete", "patch"):
                continue

            matched = False

            # 策略1: tag 名称匹配
            for tag in info.get("tags", []):
                tag_lower = tag.lower()
                if any(t in tag_lower for t in all_terms):
                    matched = True
                    matched_tags.add(tag)
                    break

            # 策略2: URL module 段匹配（第3段）
            if not matched:
                segments = path.strip("/").split("/")
                if len(segments) >= 3:
                    seg = segments[2].lower()
                    if any(t in seg for t in all_terms):
                        matched = True

            # 策略3: URL 任意段匹配
            if not matched:
                path_lower = path.lower()
                if any(t in path_lower for t in all_terms):
                    matched = True

            if matched:
                results.append((path, method, info))

    return results, matched_tags


def get_api_by_path(swagger, path, method="post"):
    """精确/模糊路径匹配"""
    paths = swagger.get("paths", {})

    # 精确匹配
    if path in paths:
        endpoint = paths[path]
        for m in [method, "get", "post", "put", "delete"]:
            if m in endpoint:
                return [(path, m, endpoint[m])]

    # 模糊路径匹配
    matches = []
    path_lower = path.lower()
    for p, methods in paths.items():
        if path_lower in p.lower():
            for m, info in methods.items():
                if m in ("get", "post", "put", "delete", "patch"):
                    matches.append((p, m, info))
    return matches


def get_apis_by_tag(swagger, tag_name):
    """按 tag 精确/模糊匹配，返回该 tag 下所有接口"""
    tag_lower = tag_name.lower()
    results = []

    for path, methods in swagger.get("paths", {}).items():
        for method, info in methods.items():
            if method not in ("get", "post", "put", "delete", "patch"):
                continue
            for tag in info.get("tags", []):
                if tag_lower in tag.lower():
                    results.append((path, method, info))
                    break

    return results


# ─── 输出格式化 ──────────────────────────────────────────────────────

def format_fields(fields, indent=0):
    """格式化字段树为可读文本"""
    prefix = "  " * indent
    lines = []

    for name, info in fields.items():
        if name.startswith("__"):
            continue

        if not isinstance(info, dict):
            continue

        req = "必填" if info.get("required") else "可选"
        typ = info.get("type", "any")
        desc = info.get("description", "")

        # 枚举
        if "enum" in info:
            enum_vals = info["enum"]
            comments = info.get("enumComments", {})
            varnames = info.get("enumVarnames", [])
            line = f"{prefix}• {name} [{typ}] ({req}) - {desc}"
            lines.append(line)
            if comments:
                for vn, comment in comments.items():
                    lines.append(f"{prefix}    {vn} = {comment}")
            elif varnames and len(varnames) == len(enum_vals):
                for val, vn in zip(enum_vals, varnames):
                    lines.append(f"{prefix}    {val} = {vn}")
            else:
                lines.append(f"{prefix}    枚举值: {enum_vals}")
            continue

        line = f"{prefix}• {name} [{typ}] ({req})"
        if desc:
            line += f" - {desc}"
        fmt = info.get("format")
        if fmt:
            line += f"  (format: {fmt})"
        lines.append(line)

        # 嵌套对象
        if "fields" in info and isinstance(info["fields"], dict):
            lines += format_fields(info["fields"], indent + 1)
        # 数组元素
        if "items" in info and isinstance(info["items"], dict):
            lines.append(f"{prefix}  数组元素:")
            lines += format_fields(info["items"], indent + 2)

    return lines


def print_api_detail(swagger, path, method, info):
    """打印单个接口详情"""
    detail = extract_api_detail(swagger, path, method, info)

    print("=" * 64)
    print(f"  路径: {detail['path']}")
    print(f"  方法: {detail['method']}")
    print(f"  摘要: {detail['summary']}")
    tags = detail.get("tags", [])
    if tags:
        print(f"  模块: {', '.join(tags)}")
    module = detail.get("module", "")
    if module:
        print(f"  路径模块: {module}")
    print(f"  需认证: {'是' if detail.get('secure') else '否'}")

    warnings = detail.get("warnings", [])
    if warnings:
        for w in warnings:
            print(f"  ⚠ {w}")

    print()

    # 入参
    print("  【入参】")
    if detail.get("queryParams"):
        print("  Query 参数:")
        for p in detail["queryParams"]:
            req = "必填" if p["required"] else "可选"
            print(f"    • {p['name']} [{p['type']}] ({req}) - {p.get('description', '')}")

    if detail.get("formParams"):
        print("  FormData 参数:")
        for p in detail["formParams"]:
            req = "必填" if p["required"] else "可选"
            print(f"    • {p['name']} [{p['type']}] ({req}) - {p.get('description', '')}")

    if detail.get("requestBody"):
        rb = detail["requestBody"]
        type_name = rb.get("typeName", "")
        if type_name:
            print(f"  Body 类型: {type_name}")
        fields = rb.get("fields", {})
        if fields:
            lines = format_fields(fields, indent=2)
            for line in lines:
                print(line)
        elif not detail.get("queryParams") and not detail.get("formParams"):
            print("    (无参数)")

    if not detail.get("requestBody") and not detail.get("queryParams") and not detail.get("formParams"):
        print("    (无参数)")

    print()

    # 出参
    print("  【出参】")
    if detail.get("response"):
        resp = detail["response"]
        type_name = resp.get("typeName", "")
        if type_name:
            print(f"  类型: {type_name}")
        fields = resp.get("fields", {})
        if fields:
            lines = format_fields(fields, indent=2)
            for line in lines:
                print(line)
        elif type_name == "string":
            print("    (返回 string)")
    else:
        print("    (无结构化定义)")

    print("=" * 64)


def print_api_list(results, title=None):
    """打印接口列表（紧凑格式）"""
    if title:
        print(f"\n{title}")
    print(f"共 {len(results)} 个接口:\n")
    for path, method, info in results:
        tags = info.get("tags", [])
        tag_str = f"[{tags[0]}]" if tags else ""
        print(f"  {method.upper():6} {path}  {tag_str} {info.get('summary', '')}")


def list_all_apis(swagger):
    """按 tag 分组列出所有接口"""
    tag_map = defaultdict(list)

    for path, methods in swagger.get("paths", {}).items():
        for method, info in methods.items():
            if method in ("get", "post", "put", "delete", "patch"):
                tags = info.get("tags", ["未分类"])
                for tag in tags:
                    tag_map[tag].append({
                        "path": path,
                        "method": method.upper(),
                        "summary": info.get("summary", ""),
                    })

    total = 0
    for tag, apis in sorted(tag_map.items()):
        print(f"\n[{tag}] ({len(apis)} 个接口)")
        for api in apis:
            print(f"  {api['method']:6} {api['path']}  - {api['summary']}")
        total += len(apis)

    print(f"\n共 {len(tag_map)} 个模块, {total} 个接口")


def print_json_detail(swagger, results):
    """输出 JSON 格式的完整接口定义（供 code-generator 使用）"""
    details = []
    for path, method, info in results:
        details.append(extract_api_detail(swagger, path, method, info))
    print(json.dumps(details, ensure_ascii=False, indent=2))


# ─── CLI ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Swagger/OpenAPI 接口提取工具 (api-adapt Match 阶段)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  %(prog)s --file swagger.json --list
  %(prog)s --file swagger.json --search "签到"
  %(prog)s --file swagger.json --module "账号"
  %(prog)s --file swagger.json --path /api/web/acc/list
  %(prog)s --file swagger.json --tag "签到" --detail
  %(prog)s --file swagger.json --search "媒体" --json
        """,
    )

    # 数据源
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--url", help="Swagger JSON URL")
    source.add_argument("--file", help="本地 Swagger JSON 文件路径")

    # 操作
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--path", help="按接口路径查询（精确或模糊）")
    action.add_argument("--search", help="模糊搜索（匹配路径、名称、描述、标签）")
    action.add_argument("--module", help="按模块搜索（匹配 tag 名称或 URL 路径段）")
    action.add_argument("--tag", help="按 tag 名称筛选（精确或模糊）")
    action.add_argument("--list", action="store_true", help="列出所有接口")

    # 选项
    parser.add_argument("--detail", action="store_true", help="显示匹配接口的完整定义（入参/出参）")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式（供 code-generator 消费）")
    parser.add_argument("--method", default="post", help="HTTP 方法偏好，默认 post")
    parser.add_argument("--save", help="将 Swagger JSON 保存到本地文件")
    parser.add_argument("--terms", help="LLM 扩展关键词组，格式: '词1,词2|词3,词4'（| 分隔AND组，, 分隔OR同义词）")

    args = parser.parse_args()

    swagger = fetch_swagger(url=args.url, file=args.file)

    version = detect_version(swagger)
    if not args.json:
        print(f"[Swagger {version}] ", end="")
        total_paths = sum(
            1 for methods in swagger.get("paths", {}).values()
            for m in methods if m in ("get", "post", "put", "delete", "patch")
        )
        total_defs = len(swagger.get("definitions", swagger.get("components", {}).get("schemas", {})))
        print(f"{total_paths} 个接口, {total_defs} 个类型定义")

    if args.save:
        with open(args.save, "w", encoding="utf-8") as f:
            json.dump(swagger, f, ensure_ascii=False, indent=2)
        print(f"[已保存] → {args.save}")

    # ── 列出所有接口 ──
    if args.list:
        list_all_apis(swagger)
        return

    # ── 精确路径查询 ──
    if args.path:
        results = get_api_by_path(swagger, args.path, args.method)
        if not results:
            print(f"\n[未找到] 路径: {args.path}")
            # 尝试模糊搜索给提示
            keyword = args.path.strip("/").split("/")[-1]
            fuzzy = search_apis(swagger, keyword)
            if fuzzy:
                print_api_list(fuzzy[:10], f"你是否在找（按 '{keyword}' 搜索）:")
            return

        if len(results) == 1 or args.detail:
            for path, method, info in results:
                if args.json:
                    print_json_detail(swagger, [(path, method, info)])
                else:
                    print_api_detail(swagger, path, method, info)
        else:
            print_api_list(results, f"找到 {len(results)} 个匹配:")
            print("\n提示: 加 --detail 查看完整定义")
        return

    # ── 模糊搜索 ──
    if args.search:
        results = search_apis(swagger, args.search, terms=args.terms)
        if not results:
            print(f"\n[未找到] 搜索: '{args.search}'")
            return

        if args.json:
            print_json_detail(swagger, results)
        elif args.detail:
            for path, method, info in results:
                print_api_detail(swagger, path, method, info)
        elif len(results) == 1:
            print_api_detail(swagger, *results[0])
        else:
            print_api_list(results, f"搜索 '{args.search}':")
            print("\n提示: 加 --detail 查看完整定义, 加 --json 输出结构化数据")
        return

    # ── 模块搜索 ──
    if args.module:
        results, matched_tags = search_by_module(swagger, args.module, terms=args.terms)
        if not results:
            print(f"\n[未找到] 模块: '{args.module}'")
            return

        if matched_tags:
            print(f"匹配的模块 (tags): {', '.join(sorted(matched_tags))}")

        if args.json:
            print_json_detail(swagger, results)
        elif args.detail:
            for path, method, info in results:
                print_api_detail(swagger, path, method, info)
        else:
            print_api_list(results, f"模块 '{args.module}':")
            print("\n提示: 加 --detail 查看完整定义, 加 --json 输出结构化数据")
        return

    # ── 按 tag 筛选 ──
    if args.tag:
        results = get_apis_by_tag(swagger, args.tag)
        if not results:
            print(f"\n[未找到] Tag: '{args.tag}'")
            return

        if args.json:
            print_json_detail(swagger, results)
        elif args.detail:
            for path, method, info in results:
                print_api_detail(swagger, path, method, info)
        else:
            print_api_list(results, f"Tag '{args.tag}':")
            print("\n提示: 加 --detail 查看完整定义, 加 --json 输出结构化数据")
        return


if __name__ == "__main__":
    main()
