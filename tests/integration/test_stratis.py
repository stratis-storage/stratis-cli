# Copyright 2016 Red Hat, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""
Test 'stratisd'.
"""

from unittest.mock import patch

import dbus

from dbus_python_client_gen import (
    DPClientGetPropertyContext,
    DPClientInvocationError,
    DPClientMethodCallContext,
)
from stratis_cli import StratisCliErrorCodes, run
from stratis_cli._actions import MANAGER_0_INTERFACE
from stratis_cli._errors import StratisCliStratisdVersionError

from ._misc import RUNNER, TEST_RUNNER, RunTestCase, SimTestCase

_ERROR = StratisCliErrorCodes.ERROR


class StratisTestCase(SimTestCase):
    """
    Test meta information about stratisd.
    """

    _MENU = ["--propagate", "daemon"]

    def test_stratis_version(self):
        """
        Getting version should just succeed.
        """
        command_line = self._MENU + ["version"]
        TEST_RUNNER(command_line)


class PropagateTestCase(RunTestCase):
    """
    Verify correct operation of --propagate flag.
    """

    def test_propagate(self):
        """
        If propagate is set, the expected exception will propagate.
        """
        command_line = ["--propagate", "daemon", "version"]
        self.check_error(dbus.exceptions.DBusException, command_line, _ERROR)

    def test_not_propagate(self):
        """
        If propagate is not set, the exception will be SystemExit.
        """
        command_line = ["daemon", "version"]
        with self.assertRaises(SystemExit):
            RUNNER(command_line)


class StratisdVersionTestCase(SimTestCase):
    """
    Test behavior of stratis on incompatible versions of stratisd.
    """

    def test_outdated_stratisd_version(self):
        """
        Verify that an outdated version of stratisd will produce a
        StratisCliStratisdVersionError.
        """
        from stratis_cli._actions import _data  # noqa: PLC0415

        command_line = ["--propagate", "daemon", "version"]
        with patch.object(
            _data.Manager0.Properties.Version, "Get", return_value="1.0.0"
        ):
            self.check_error(StratisCliStratisdVersionError, command_line, _ERROR)

    def test_minimum_stratisd_version(self):
        """
        Verify that a version of stratisd that is at least the minimum
        version but less than the sufficient version is accepted when the
        --allow-minimum-stratisd-version flag is passed, and rejected when
        it is not.
        """
        from stratis_cli._actions import _data  # noqa: PLC0415

        with (
            patch(
                "stratis_cli._actions._stratisd_version.MINIMUM_STRATISD_VERSION",
                "3.9.0",
            ),
            patch(
                "stratis_cli._actions._stratisd_version.SUFFICIENT_STRATISD_VERSION",
                "3.9.2",
            ),
            patch.object(
                _data.Manager0.Properties.Version, "Get", return_value="3.9.1"
            ),
        ):
            with self.subTest(allowed=True):
                command_line = [
                    "--propagate",
                    "--allow-minimum-stratisd-version",
                    "daemon",
                    "version",
                ]
                RUNNER(command_line)

            with self.subTest(allowed=False):
                command_line = ["--propagate", "daemon", "version"]
                self.check_error(StratisCliStratisdVersionError, command_line, _ERROR)


class TestTimeoutErrorResponse(SimTestCase):
    """
    Test stratisd error response when timing out on different methods.
    """

    def test_stratisd_version_not_return(self):
        """
        Verify behavior of stratisd Version not obtained in reasonable time.
        Fake the correct D-Bus exception.
        """
        from stratis_cli._actions import _data  # noqa: PLC0415

        command_line = ["--propagate", "key", "list"]

        class _VersionGetter:
            @staticmethod
            def Get(_):
                """
                Mock Get method.
                """
                dbus_exception = dbus.exceptions.DBusException("msg")
                dbus_exception._dbus_error_name = "org.freedesktop.DBus.Error.NoReply"
                raise DPClientInvocationError(
                    "fake timeout error",
                    MANAGER_0_INTERFACE,
                    DPClientGetPropertyContext("Version"),
                ) from dbus_exception

        with patch.object(_data.Manager0.Properties.Version, "Get", _VersionGetter.Get):
            self.check_error(DPClientInvocationError, command_line, _ERROR)

    def test_dbus_action_method_not_return(self):
        """
        Verify behavior of stratisd ListKeys method result not obtained in
        reasonable time. Fake the correct D-Bus exception.
        """
        command_line = ["--propagate", "key", "list"]

        from stratis_cli._actions import _data  # noqa: PLC0415

        class _KeyLister:
            @staticmethod
            def ListKeys(_object, _args):
                """
                Mock ListKeys method.
                """
                dbus_exception = dbus.exceptions.DBusException("msg")
                dbus_exception._dbus_error_name = "org.freedesktop.DBus.Error.NoReply"
                raise DPClientInvocationError(
                    "fake timeout error",
                    "intf",
                    DPClientMethodCallContext("ListKeys", []),
                ) from dbus_exception

        with patch.object(_data.Manager.Methods, "ListKeys", _KeyLister.ListKeys):
            self.check_error(DPClientInvocationError, command_line, _ERROR)


class KeyboardInterruptTestCase(SimTestCase):
    """
    Test behavior of stratis on KeyboardInterrupt.
    """

    def test_catch_keyboard_exception(self):
        """
        Verify that the KeyboardInterrupt is propagated by the run() method.
        ./bin/stratis contains a try block at the outermost level which
        then catches the KeyboardInterrupt and exits with an error message.
        The KeyboardInterrupt is most likely raised in the dbus-python
        method which is actually communicating on the D-Bus, but it is
        fairly difficult to get at that method. Instead settle for getting
        at the calling method generated by dbus-python-client-gen.
        """

        from stratis_cli._actions import _data  # noqa: PLC0415

        with patch.object(
            _data.Manager0.Properties.Version, "Get", side_effect=KeyboardInterrupt()
        ):
            with self.assertRaises(KeyboardInterrupt):
                run()(["daemon", "version"])
