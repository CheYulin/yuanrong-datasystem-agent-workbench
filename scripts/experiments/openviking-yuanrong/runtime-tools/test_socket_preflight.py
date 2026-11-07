#!/usr/bin/env python3
"""Real loopback sockets: active listeners rejected, closed TIME_WAIT ports allowed."""
import errno
import importlib.util
from pathlib import Path
import socket
import sys
import time
import unittest

source=Path(sys.argv.pop(1)) if __name__=='__main__' and len(sys.argv)>1 and not sys.argv[1].startswith('-') else Path(__file__).with_name('lifecycle.py')
spec=importlib.util.spec_from_file_location('owned_lifecycle',source);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class SocketPreflight(unittest.TestCase):
 def test_active_listener_rejected(self):
  with socket.socket()as listener:
   listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
   listener.bind(('127.0.0.1',0));listener.listen(1);port=listener.getsockname()[1]
   with self.assertRaises(OSError)as raised:module.assert_loopback_port_available(port)
   self.assertEqual(raised.exception.errno,errno.EADDRINUSE)
 def test_time_wait_does_not_masquerade_as_listener(self):
  listener=socket.socket();peer=socket.socket()
  try:
   listener.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
   listener.bind(('127.0.0.1',0));listener.listen(1);port=listener.getsockname()[1]
   peer.connect(listener.getsockname());accepted,_=listener.accept();accepted.close()
   self.assertEqual(peer.recv(1),b'');peer.close();listener.close()
   deadline=time.monotonic()+1;observed=False
   while time.monotonic()<deadline:
    for line in Path('/proc/net/tcp').read_text().splitlines()[1:]:
     fields=line.split()
     if int(fields[1].rsplit(':',1)[1],16)==port and fields[3]=='06':observed=True;break
    if observed:break
    time.sleep(.01)
   self.assertTrue(observed,'test must observe actual kernel TIME_WAIT')
   with socket.socket()as plain:
    with self.assertRaises(OSError)as raised:plain.bind(('127.0.0.1',port))
    self.assertEqual(raised.exception.errno,errno.EADDRINUSE)
   module.assert_loopback_port_available(port)
  finally:peer.close();listener.close()

if __name__=='__main__':unittest.main()
