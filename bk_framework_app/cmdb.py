# -*- coding: utf-8 -*-
"""
Tencent is pleased to support the open source community by making 蓝鲸智云PaaS平台社区版 (BlueKing PaaS Community
Edition) available.
Copyright (C) 2017-2021 THL A29 Limited, a Tencent company. All rights reserved.
Licensed under the MIT License (the "License"); you may not use this file except in compliance with the License.
You may obtain a copy of the License at
http://opensource.org/licenses/MIT
Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on
    an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License for the
specific language governing permissions and limitations under the License.
"""

import json
import os
from typing import Any

import requests
from blueapps.core.exceptions import ApiNetworkError
from blueapps.core.exceptions import ApiResultError
from blueapps.utils.logger import logger
from django.conf import settings
from django.http import HttpRequest

CMDB_GATEWAY_NAME = "bk-cmdb"
CMDB_STAGE = "prod"
SEARCH_BUSINESS_PATH = "/api/v3/open/biz/search/0"
SEARCH_BUSINESS_FIELDS = [
    "bk_biz_id",
    "bk_biz_name",
    "bk_biz_maintainer",
    "create_time",
]
SEARCH_BUSINESS_PAGE_LIMIT = 200
REQUEST_TIMEOUT_SECONDS = 15


def search_business(request: HttpRequest) -> list[dict[str, Any]]:
    """
    查询当前用户可见的 CMDB 业务列表。

    :param request: Django 请求对象，用于读取登录 Cookie 中的 bk_token
    :return: 业务字典列表
    :raises ApiResultError: 缺少网关配置或接口返回失败
    :raises ApiNetworkError: 请求网关网络异常
    """
    payload = _call_search_business(request)
    data = payload.get("data") or {}
    businesses = data.get("info") or []
    return businesses


def _call_search_business(request: HttpRequest) -> dict[str, Any]:
    """调用 bk-cmdb 的 open_search_business 接口。"""
    url = _build_search_business_url()
    headers = _build_auth_headers(request)
    body = {
        "fields": SEARCH_BUSINESS_FIELDS,
        "page": {
            "start": 0,
            "limit": SEARCH_BUSINESS_PAGE_LIMIT,
            "sort": "",
        },
    }
    try:
        response = requests.post(url, headers=headers, json=body, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.RequestException as exc:
        logger.exception("request cmdb search_business failed: %s", exc)
        raise ApiNetworkError(message=f"请求 CMDB 查询业务接口网络异常: {exc}")

    try:
        payload = response.json()
    except ValueError as exc:
        logger.exception("parse cmdb search_business response failed: %s", exc)
        raise ApiResultError(message="CMDB 查询业务接口返回了无法解析的响应")

    if response.status_code >= 400 or payload.get("result") is False:
        error_message = _extract_error_message(payload, response.status_code)
        logger.error("cmdb search_business failed: %s", error_message)
        raise ApiResultError(message=error_message)
    return payload


def _build_search_business_url() -> str:
    """拼接 CMDB 查询业务的网关地址。"""
    tmpl = (getattr(settings, "BK_API_URL_TMPL", "") or os.getenv("BK_API_URL_TMPL", "")).rstrip("/")
    if not tmpl:
        raise ApiResultError(message="缺少 BK_API_URL_TMPL 配置，无法请求 CMDB 网关")
    endpoint = tmpl.format(api_name=CMDB_GATEWAY_NAME)
    return f"{endpoint}/{CMDB_STAGE}/{SEARCH_BUSINESS_PATH.lstrip('/')}"


def _build_auth_headers(request: HttpRequest) -> dict[str, str]:
    """构造网关鉴权请求头。"""
    auth_payload = {
        "bk_app_code": settings.APP_CODE,
        "bk_app_secret": settings.SECRET_KEY,
    }
    bk_token = request.COOKIES.get("bk_token", "")
    if bk_token:
        auth_payload["bk_token"] = bk_token
    return {
        "Content-Type": "application/json",
        "X-Bkapi-Authorization": json.dumps(auth_payload),
    }


def _extract_error_message(payload: dict[str, Any], status_code: int) -> str:
    """从网关失败响应中提取可读错误信息。"""
    error_obj = payload.get("error")
    if isinstance(error_obj, dict) and error_obj.get("message"):
        return error_obj.get("message")
    if payload.get("message"):
        return payload.get("message")
    return f"CMDB 查询业务失败（HTTP {status_code}）"
