import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from prefinal import run
from script_syntax import observe_inline_script, MAX_SCRIPT_BYTES, TIMEOUT_SECONDS


class SyntaxTest(unittest.TestCase):
    def test_unsupported_skips_node(self):
        cases = [
            '<script type="module">export const x=1</script>',
            '<script type="application/json">{"x":1}</script>',
            '<script src="x.js">invalid code ;;</script>',
            '<script type="text/javascript" type="module">x</script>',
            '<script defer>x</script>',
            '<script/><p>text</p>',
            '<script>not closed',
            '<script>const a=1</script><script>const b=1</script>',
            '<template><script>const a=1</script></template>',
            '<script><!--\nconst a=1\n--></script>',
            '<script>' + ' ' * (MAX_SCRIPT_BYTES+1) + '</script>'
        ]
        with patch('script_syntax.subprocess.run') as launch:
            for html in cases:
                with self.subTest(html=html[:80]):
                    self.assertEqual(observe_inline_script(html)['status'], 'LIMITED')
            self.assertEqual(observe_inline_script('<!-- <script>oops</script> -->')['status'], 'NOT_PRESENT')
            self.assertIn(observe_inline_script('<title><script>const a=1</script></title>')['status'], {'NOT_PRESENT', 'LIMITED'})
            launch.assert_not_called()

    def test_type_uses_only_ascii_html_whitespace(self):
        unsupported = [
            '<script type="\u00a0text/javascript\u00a0">const x={;</script>',
            '<script type=\u00a0text/javascript>const x={;</script>',
            '<script type="&#160;text/javascript">const x={;</script>',
            '<script type="\vtext/javascript">const x={;</script>',
            '<script type="\x1ctext/javascript">const x={;</script>',
            '<script type="\u2003">const x={;</script>',
            '<script type="text/javascript\u2028">const x={;</script>',
            '<script type\u00a0="text/javascript">const x={;</script>',
            '<script type="text/javascript"\u00a0>const x={;</script>',
            '<script type=\vtext/javascript>const x={;</script>',
            '<script type\v="text/javascript">const x={;</script>',
            '<script type="text/javascript"\v>const x={;</script>'
        ]
        with patch('script_syntax.shutil.which') as locate, patch('script_syntax.subprocess.run') as launch:
            for html in unsupported:
                with self.subTest(html=html):
                    self.assertEqual(observe_inline_script(html)['status'], 'LIMITED')
            locate.assert_not_called()
            launch.assert_not_called()
        with patch('script_syntax.shutil.which', return_value='/trusted/node'), patch(
                'script_syntax.subprocess.run', return_value=subprocess.CompletedProcess([],0,b'',b'')) as launch:
            self.assertEqual(observe_inline_script('<script type=" \tText/JavaScript\r\n\f ">const x=1</script>')['status'],'PARSED')
            launch.assert_called_once()

    def test_missing_node(self):
        with patch('script_syntax.shutil.which', return_value=None), patch('script_syntax.subprocess.run') as launch:
            self.assertEqual(observe_inline_script('<script>const a=1</script>')['status'], 'LIMITED')
            launch.assert_not_called()

    def test_unknown_tool_failure_and_timeout(self):
        html = '<script>const a=1</script>'
        with patch('script_syntax.shutil.which', return_value='/trusted/node'):
            for err in (OSError("unknown"), subprocess.TimeoutExpired("node", TIMEOUT_SECONDS)):
                with patch('script_syntax.subprocess.run', side_effect=err) as launch:
                    self.assertEqual(observe_inline_script(html)['status'], 'LIMITED')
                    launch.assert_called_once()
            with patch('script_syntax.subprocess.run', return_value=subprocess.CompletedProcess([],1,b'',b'not a parser error')) as launch:
                self.assertEqual(observe_inline_script(html)['status'], 'LIMITED')
                launch.assert_called_once_with(['/trusted/node','--check','--input-type=commonjs','-'],
                    input=b'const a=1',capture_output=True,timeout=TIMEOUT_SECONDS,cwd='/',env={},check=False)

    @unittest.skipUnless(shutil.which('node'), 'operator Node unavailable')
    def test_real_parse_no_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp)/"must-not-exist"
            body = 'throw new Error("must not execute"); require("node:fs").writeFileSync('+json.dumps(str(marker))+',"oops");'
            self.assertEqual(observe_inline_script('<title>Normal title</title><script type="text/javascript">'+body+'</script>')['status'],'PARSED')
            self.assertFalse(marker.exists())

    @unittest.skipUnless(shutil.which('node'), 'operator Node unavailable')
    def test_real_syntax_attribution_and_default_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'draft';root.mkdir()
            page=root/'index.html'; page.write_text('<html lang="en"><body><script>\nconst x={a:1;\n</script></body></html>')
            manifest=json.dumps({'entry':'draft/index.html','expected_lang':'en','assets':{}}).encode()
            before=page.read_bytes()
            default=run(root,manifest)
            self.assertEqual(default['status'],'LIMITED')
            self.assertNotIn('inline_script_syntax',default)
            observed=run(root,manifest,check_inline_syntax=True)
            self.assertEqual(observed['status'],'NEEDS_FIX')
            self.assertEqual(observed['inline_script_syntax'],{'status':'SYNTAX_ERROR','script_start_tag_line':1,'script_relative_line':2})
            self.assertEqual(observed['literal_scope'],default['literal_scope'])
            self.assertEqual(observed['language'],default['language'])
            self.assertEqual(page.read_bytes(),before)
            self.assertEqual(observed['source_snapshot']['sha256'],hashlib.sha256(before).hexdigest())

if __name__ == '__main__':
    unittest.main()
