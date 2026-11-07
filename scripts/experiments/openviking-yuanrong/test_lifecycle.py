import importlib.util,unittest
from pathlib import Path
from unittest.mock import patch
s=importlib.util.spec_from_file_location('lifecycle',Path(__file__).with_name('lifecycle.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class StopOwnershipTests(unittest.TestCase):
 def state(self):return {'owner':'expected-owner','units':[{'name':'ovyr-test-c','invocation_id':'original-invocation'}]}
 def test_wrong_owner_never_stops_process(self):
  with patch.object(m,'show',return_value={'ActiveState':'active','Description':'someone-else'}),patch.object(m,'command')as command:
   with self.assertRaises(RuntimeError):m.stop_units(self.state())
   command.assert_not_called()
 def test_reused_unit_never_stops_replacement(self):
  with patch.object(m,'show',return_value={'ActiveState':'active','Description':'expected-owner','InvocationID':'replacement'}),patch.object(m,'command')as command:
   with self.assertRaises(RuntimeError):m.stop_units(self.state())
   command.assert_not_called()
 def test_terminal_unit_is_not_restarted_or_signalled(self):
  with patch.object(m,'show',return_value={'ActiveState':'failed'}),patch.object(m,'command')as command:
   result=m.stop_units(self.state());self.assertTrue(result[0]['already_terminal']);command.assert_not_called()
if __name__=='__main__':unittest.main()
