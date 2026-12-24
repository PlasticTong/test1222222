# -*- coding: utf-8 -*-
"""
Tencent is pleased to support the open source community by making 蓝鲸智云PaaS平台社区版 (BlueKing PaaS Community
Edition) available.
Copyright (C) 2017 THL A29 Limited, a Tencent company. All rights reserved.
Licensed under the MIT License (the "License"); you may not use this file except in compliance with the License.
You may obtain a copy of the License at
http://opensource.org/licenses/MIT
Unless required by applicable law or agreed to in writing, software distributed under the License is distributed on
an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the License for the
specific language governing permissions and limitations under the License.
"""

from unittest.mock import Mock
from unittest.mock import patch

import requests
from blueapps.core.exceptions import ApiNetworkError
from blueapps.core.exceptions import ApiResultError
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.test import SimpleTestCase
from django.test import override_settings


SEARCH_BUSINESS_SUCCESS = {
    "result": True,
    "code": 0,
    "message": "",
    "permission": None,
    "data": {
        "count": 1,
        "info": [
            {
                "bk_biz_id": 2,
                "bk_biz_name": "蓝鲸",
                "bk_biz_maintainer": "admin",
                "create_time": "2024-01-02 03:04:05",
                "default": 0,
            }
        ],
    },
}


class SearchBusinessClientTest(SimpleTestCase):
    """CMDB 业务查询封装。"""

    def setUp(self):
        self.factory = RequestFactory()
        self.request = self.factory.get("/")
        self.request.COOKIES = {"bk_token": "token-from-cookie"}

    @override_settings(
        BK_API_URL_TMPL="http://bkapi.example.com/api/{api_name}",
        APP_CODE="blueapps-demo",
        SECRET_KEY="secret",
    )
    @patch("bk_framework_app.cmdb.requests.post")
    def test_search_business_returns_visible_businesses(self, mock_post):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = SEARCH_BUSINESS_SUCCESS
        mock_post.return_value = mock_response

        from bk_framework_app.cmdb import search_business

        businesses = search_business(self.request)

        self.assertEqual(
            businesses,
            [
                {
                    "bk_biz_id": 2,
                    "bk_biz_name": "蓝鲸",
                    "bk_biz_maintainer": "admin",
                    "create_time": "2024-01-02 03:04:05",
                    "default": 0,
                }
            ],
        )
        mock_post.assert_called_once()
        called_url = mock_post.call_args.args[0]
        self.assertEqual(
            called_url,
            "http://bkapi.example.com/api/bk-cmdb/prod/api/v3/open/biz/search/0",
        )
        auth_header = mock_post.call_args.kwargs["headers"]["X-Bkapi-Authorization"]
        self.assertIn("token-from-cookie", auth_header)
        self.assertIn("blueapps-demo", auth_header)

    @override_settings(
        BK_API_URL_TMPL="http://bkapi.example.com/api/{api_name}",
        APP_CODE="blueapps-demo",
        SECRET_KEY="secret",
    )
    @patch("bk_framework_app.cmdb.requests.post")
    def test_search_business_raises_when_cmdb_returns_failure(self, mock_post):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "result": False,
            "code": 1199000,
            "message": "查询业务失败",
            "permission": None,
            "data": None,
        }
        mock_post.return_value = mock_response

        from bk_framework_app.cmdb import search_business

        with self.assertRaises(ApiResultError) as ctx:
            search_business(self.request)
        self.assertIn("查询业务失败", ctx.exception.message)

    @override_settings(BK_API_URL_TMPL="")
    @patch.dict("os.environ", {"BK_API_URL_TMPL": ""})
    def test_search_business_raises_when_gateway_tmpl_missing(self):
        from bk_framework_app.cmdb import search_business

        with self.assertRaises(ApiResultError) as ctx:
            search_business(self.request)
        self.assertIn("BK_API_URL_TMPL", ctx.exception.message)

    @override_settings(
        BK_API_URL_TMPL="http://bkapi.example.com/api/{api_name}",
        APP_CODE="blueapps-demo",
        SECRET_KEY="secret",
    )
    @patch("bk_framework_app.cmdb.requests.post")
    def test_search_business_raises_when_network_fails(self, mock_post):
        mock_post.side_effect = requests.RequestException("connection refused")

        from bk_framework_app.cmdb import search_business

        with self.assertRaises(ApiNetworkError) as ctx:
            search_business(self.request)
        self.assertIn("connection refused", ctx.exception.message)


class HomeBusinessListTest(SimpleTestCase):
    """首页展示 CMDB 业务列表。"""

    def setUp(self):
        self.factory = RequestFactory()
        self.request = self.factory.get("/")
        self.request.COOKIES = {"bk_token": "token-from-cookie"}
        self.request.user = AnonymousUser()

    @patch("bk_framework_app.views.search_business")
    def test_home_lists_cmdb_businesses(self, mock_search):
        mock_search.return_value = [
            {
                "bk_biz_id": 2,
                "bk_biz_name": "蓝鲸",
                "bk_biz_maintainer": "admin",
                "create_time": "2024-01-02 03:04:05",
            }
        ]

        from bk_framework_app.views import home

        response = home(self.request)
        content = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("蓝鲸", content)
        self.assertIn("admin", content)
        self.assertIn("2024-01-02 03:04:05", content)
        self.assertIn(">2<", content)

    @patch("bk_framework_app.views.search_business")
    def test_home_shows_error_when_cmdb_query_fails(self, mock_search):
        mock_search.side_effect = ApiResultError(message="没有 CMDB 查询权限")

        from bk_framework_app.views import home

        response = home(self.request)
        content = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("没有 CMDB 查询权限", content)

    @patch("bk_framework_app.views.search_business")
    def test_home_shows_empty_state_when_no_business(self, mock_search):
        mock_search.return_value = []

        from bk_framework_app.views import home

        response = home(self.request)
        content = response.content.decode("utf-8")
        self.assertEqual(response.status_code, 200)
        self.assertIn("暂无业务数据", content)
