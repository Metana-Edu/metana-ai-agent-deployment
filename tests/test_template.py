"""Offline contract checks; no API keys, dependencies, database service, or HTTP server required."""
import ast
import asyncio
from html import escape
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
import secrets
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Isolate third-party network/environment imports for deterministic offline checks.
requests = types.ModuleType('requests')
requests.RequestException = type('RequestException', (Exception,), {})
requests.Timeout = type('Timeout', (requests.RequestException,), {})
requests.ConnectionError = type('ConnectionError', (requests.RequestException,), {})
requests.post = Mock()
dotenv = types.ModuleType('dotenv')
dotenv.load_dotenv = lambda: None
sys.modules['requests'] = requests
sys.modules['dotenv'] = dotenv
import storage
import tools
import config
import agent

class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original_db = storage.DB_PATH
        storage.DB_PATH = Path(self.temp.name) / 'agent_data.db'
        agent.CONVERSATION_HISTORY.clear()
        requests.post.reset_mock()
    def tearDown(self):
        storage.DB_PATH = self.original_db
        self.temp.cleanup()
    def test_files_parse_and_template_matches_the_course_architecture(self):
        for path in ROOT.glob('*.py'):
            ast.parse(path.read_text(encoding='utf-8'))
        # get_current_time exists in tools.py, but wiring it in is the Lesson 7 exercise.
        expected = {'add_task', 'list_tasks', 'complete_task', 'save_note', 'search_notes'}
        self.assertTrue(callable(tools.get_current_time))
        self.assertEqual(set(agent.AVAILABLE_TOOLS), expected)
        self.assertEqual({schema['name'] for schema in agent.TOOL_SCHEMAS}, expected)
        self.assertEqual(agent.MAX_STEPS, 5)
        self.assertEqual(agent.MAX_HISTORY_MESSAGES, 10)
        render = (ROOT / 'render.yaml').read_text(encoding='utf-8')
        self.assertIn('plan: free', render)
        self.assertIn('uvicorn whatsapp_server:app --host 0.0.0.0 --port $PORT', render)
        self.assertIn('key: LLM_API_KEY\n        sync: false', render)
        self.assertIn('key: WEB_CHAT_PASSWORD\n        sync: false', render)
    def test_tasks_notes_and_user_scoping(self):
        result = tools.add_task('Learn AI with Metana', 'learner-a')
        task_id = result['task']['id']
        self.assertEqual(tools.list_tasks('learner-b')['count'], 0)
        self.assertEqual(tools.complete_task(task_id, 'learner-b')['status'], 'error')
        self.assertEqual(tools.complete_task(task_id, 'learner-a')['status'], 'success')
        tools.save_note('Metana AI learning project', 'learner-a')
        self.assertEqual(tools.search_notes('metana', 'learner-a')['count'], 1)
        self.assertEqual(tools.search_notes('metana', 'learner-b')['count'], 0)
        self.assertEqual(tools.add_task(' ', 'learner-a')['status'], 'error')
    def test_reset_preserves_database_but_clears_only_that_users_memory(self):
        tools.add_task('Keep this task', 'learner-a')
        agent.CONVERSATION_HISTORY['learner-a'] = [{'role': 'user', 'content': 'old'}]
        agent.CONVERSATION_HISTORY['learner-b'] = [{'role': 'user', 'content': 'keep'}]
        agent.generate_reply('/reset', 'learner-a')
        self.assertEqual(agent.CONVERSATION_HISTORY['learner-a'], [])
        self.assertEqual(len(agent.CONVERSATION_HISTORY['learner-b']), 1)
        self.assertEqual(tools.list_tasks('learner-a')['count'], 1)
    def test_agent_loop_executes_a_tool_then_uses_the_result(self):
        replies = [{'type': 'tool_call', 'tool_name': 'add_task', 'arguments': {'title': 'Build with Metana', 'user_id': 'forged'}}, {'type': 'text', 'content': 'Task saved.'}]
        with patch.object(agent, 'call_model_api', side_effect=replies) as model:
            self.assertEqual(agent.generate_reply('Add a task', 'learner-a'), 'Task saved.')
            self.assertEqual(model.call_count, 2)
        self.assertEqual(tools.list_tasks('learner-a')['count'], 1)
        self.assertEqual(tools.list_tasks('forged')['count'], 0)
    def test_utc_output_is_actually_utc(self):
        expected = datetime(2026, 10, 30, 12, 0, tzinfo=timezone.utc)
        fake = Mock()
        fake.now.return_value = expected
        with patch.object(tools, 'datetime', fake):
            self.assertEqual(tools.get_current_time()['current_time'], '2026-10-30 12:00:00 UTC')
            fake.now.assert_called_once_with(timezone.utc)
    def test_gemini_key_is_sent_in_a_header_not_the_url(self):
        response = Mock(status_code=200)
        response.json.return_value = {'candidates': [{'content': {'parts': [{'text': 'Hello'}]}}]}
        requests.post.return_value = response
        with patch.object(config, 'LLM_API_KEY', 'offline-test-key'):
            self.assertEqual(config.call_model_api('Be useful', 'Hello'), 'Hello')
        args, kwargs = requests.post.call_args
        self.assertNotIn('offline-test-key', args[0])
        self.assertEqual(kwargs['headers']['x-goog-api-key'], 'offline-test-key')
    def test_model_errors_do_not_echo_api_keys(self):
        error = requests.RequestException('https://example.test/?key=private-test-key')
        requests.post.side_effect = error
        try:
            with patch.object(config, 'LLM_API_KEY', 'private-test-key'):
                result = config.call_model_api('Be useful', 'Hello')
            self.assertNotIn('private-test-key', result)
        finally:
            requests.post.side_effect = None
    def test_browser_playground_renders_valid_javascript_and_escapes_the_name(self):
        source = ast.parse((ROOT / 'whatsapp_server.py').read_text(encoding='utf-8'))
        node = next(n for n in source.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'web_chat_playground')
        node.decorator_list = []
        namespace = {'AGENT_NAME': '<Atlas & test>', 'escape': escape}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'whatsapp_server.py', 'exec'), namespace)
        html = asyncio.run(namespace['web_chat_playground']())
        self.assertIn('&lt;Atlas &amp; test&gt;', html)
        self.assertNotIn('<Atlas & test>', html)
        self.assertIn('function (e) {', html)
        self.assertIn('`message ${sender}`', html)
        self.assertNotIn('body {{', html)
        self.assertIn('Built with Metana', html)
        # Regression: toString(36.substring(...)) is a JavaScript syntax error.
        self.assertIn('.toString(36).substring(2, 9)', html)
        self.assertIn("'X-Chat-Password': passwordField.value", html)
        self.assertNotIn('user_id', html)

    def ok_response(self, data, status=200):
        response = Mock(status_code=status, headers={})
        response.json.return_value = data
        return response
    def test_overloaded_model_falls_back_to_the_lite_model(self):
        busy = self.ok_response({'error': {'message': 'high demand'}}, 503)
        good = self.ok_response({'candidates': [{'content': {'parts': [{'text': 'Hi'}]}}]})
        requests.post.side_effect = [busy, busy, good]
        try:
            with patch.object(config, 'LLM_API_KEY', 'k'), patch.object(config.time, 'sleep'):
                self.assertEqual(config.call_model_api('x', 'Hello'), 'Hi')
        finally:
            requests.post.side_effect = None
        urls = [c.args[0] for c in requests.post.call_args_list]
        self.assertIn(config.LLM_MODEL, urls[0])
        self.assertIn(config.LLM_FALLBACK_MODEL, urls[2])
    def test_thought_signature_is_sent_back_with_the_tool_result(self):
        call_part = {'functionCall': {'name': 'list_tasks', 'args': {}, 'id': 'call-1'}, 'thoughtSignature': 'sig'}
        first = self.ok_response({'candidates': [{'content': {'role': 'model', 'parts': [call_part]}}]})
        second = self.ok_response({'candidates': [{'content': {'parts': [{'text': 'No tasks yet.'}]}}]})
        requests.post.side_effect = [first, second]
        try:
            with patch.object(config, 'LLM_API_KEY', 'k'):
                self.assertEqual(agent.generate_reply('What are my tasks?', 'learner-a'), 'No tasks yet.')
        finally:
            requests.post.side_effect = None
        contents = requests.post.call_args_list[1].kwargs['json']['contents']
        self.assertEqual(contents[1]['parts'][0], call_part)
        self.assertEqual(contents[2]['parts'][0]['functionResponse']['id'], 'call-1')
        declarations = requests.post.call_args_list[0].kwargs['json']['tools'][0]['functionDeclarations']
        self.assertNotIn('parameters', next(d for d in declarations if d['name'] == 'list_tasks'))
    def test_api_errors_are_not_saved_as_conversation_history(self):
        with patch.object(agent, 'call_model_api', return_value={'type': 'text', 'content': 'Rate limit reached (429): wait.'}):
            agent.generate_reply('Hello', 'learner-a')
        self.assertEqual(agent.CONVERSATION_HISTORY.get('learner-a', []), [])

    def chat_endpoint(self, password):
        source = ast.parse((ROOT / 'whatsapp_server.py').read_text(encoding='utf-8'))
        node = next(n for n in source.body if isinstance(n, ast.AsyncFunctionDef) and n.name == 'web_chat_endpoint')
        node.decorator_list = []
        reply = Mock(return_value='ok')
        namespace = {'WEB_CHAT_PASSWORD': password, 'WEB_CHAT_USER_ID': 'web_playground_user', 'AGENT_NAME': 'Atlas',
                     'secrets': secrets, 'JSONResponse': lambda status_code, content: (status_code, content),
                     'generate_reply': reply}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'whatsapp_server.py', 'exec'), namespace)
        return namespace['web_chat_endpoint'], reply
    def chat_request(self, password, body):
        async def json_body():
            return body
        headers = {} if password is None else {'X-Chat-Password': password}
        return types.SimpleNamespace(headers=headers, json=json_body)
    def test_web_chat_requires_the_password_and_ignores_caller_user_ids(self):
        endpoint, reply = self.chat_endpoint('')
        self.assertEqual(asyncio.run(endpoint(self.chat_request('x', {'message': 'hi'})))[0], 503)
        endpoint, reply = self.chat_endpoint('correct horse')
        self.assertEqual(asyncio.run(endpoint(self.chat_request('wrong', {'message': 'hi'})))[0], 401)
        self.assertEqual(asyncio.run(endpoint(self.chat_request(None, {'message': 'hi'})))[0], 401)
        reply.assert_not_called()
        result = asyncio.run(endpoint(self.chat_request('correct horse', {'message': 'hi', 'user_id': '15551234567'})))
        self.assertEqual(result['reply'], 'ok')
        reply.assert_called_once_with(user_message='hi', user_id='web_playground_user')

    def sender(self, version, ok):
        source = ast.parse((ROOT / 'whatsapp_server.py').read_text(encoding='utf-8'))
        node = next(n for n in source.body if isinstance(n, ast.FunctionDef) and n.name == 'send_whatsapp_reply')
        post = Mock(return_value=types.SimpleNamespace(ok=ok, status_code=200 if ok else 401))
        namespace = {'requests': types.SimpleNamespace(post=post), 're': re, 'WHATSAPP_TOKEN': 'test-token', 'WHATSAPP_PHONE_NUMBER_ID': 'test-phone-id', 'WHATSAPP_API_VERSION': version}
        exec(compile(ast.Module(body=[node], type_ignores=[]), 'whatsapp_server.py', 'exec'), namespace)
        return namespace['send_whatsapp_reply'], post
    def test_whatsapp_version_is_explicit_and_http_errors_are_not_called_sent(self):
        send, post = self.sender('v99.0', False)
        self.assertEqual(send('123', 'Hello')['status'], 'error')
        self.assertIn('/v99.0/', post.call_args.args[0])
        send, post = self.sender('', True)
        self.assertEqual(send('123', 'Hello')['status'], 'error')
        post.assert_not_called()
        send, post = self.sender('v99.0', True)
        self.assertEqual(send('123', 'Hello')['status'], 'sent')

if __name__ == '__main__':
    unittest.main()
