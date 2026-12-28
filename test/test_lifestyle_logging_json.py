"""Test importing lifestyle logging data from Garmin Connect JSON files."""

__author__ = "Jinwoo Kwon"
__copyright__ = "Copyright Tom Goetz"
__license__ = "GPL"

import datetime
import json
import os
import tempfile
import unittest

from idbutils import DbParams

from garmindb import GarminConnectLifestyleLogging
from garmindb.garmindb import GarminDb, LifestyleLogging


class TestLifestyleLoggingJson(unittest.TestCase):
    """Class for testing the import of Garmin Connect lifestyle logging JSON files."""

    def setUp(self):
        self.db_params = DbParams(db_type='sqlite', db_path=tempfile.mkdtemp())
        self.input_dir = tempfile.mkdtemp()

    def __import(self, reports):
        day = '2026-10-28'
        with open(os.path.join(self.input_dir, f'lifestyle_logging_{day}.json'), 'w') as file:
            json.dump({'calendarDate': day, 'dailyLogsReport': reports}, file)
        GarminConnectLifestyleLogging(self.db_params, self.input_dir, False, 0, simple_output=True).process()
        rows = LifestyleLogging.get_all(GarminDb(self.db_params))
        self.assertEqual({row.day for row in rows}, {datetime.datetime(2026, 10, 28)})
        return sorted((row.name, row.subtype_name, row.amount) for row in rows)

    def test_day_with_several_metrics(self):
        rows = self.__import([
            {'name': 'Alcohol', 'logStatus': 'YES', 'details': [{'subTypeName': 'BEER', 'amount': 2}, {'subTypeName': 'WINE', 'amount': 1}]},
            {'name': 'Reading', 'logStatus': 'YES'},
            {'name': 'Late Meal', 'logStatus': 'NO'},
            {'name': 'Sauna'}
        ])
        self.assertEqual(rows, [('Alcohol', 'BEER', 2), ('Alcohol', 'WINE', 1), ('Late Meal', '', 0), ('Reading', '', 1)])

    def test_custom_metric_without_subtype(self):
        rows = self.__import([{'name': 'Work', 'category': 'CUSTOM', 'logStatus': 'YES', 'details': [{'amount': 3}]}])
        self.assertEqual(rows, [('Work', '', 3)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
