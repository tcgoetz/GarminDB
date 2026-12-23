"""Test Analyze summary generation."""

__author__ = "Christopher Pruijsen"
__copyright__ = "Copyright Christopher Pruijsen"
__license__ = "GPL"

import datetime
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.append('..')

from idbutils import DbParams

import fitfile

from garmindb.analyze import Analyze
from garmindb.fitbitdb.analyze import Analyze as FitBitAnalyze
from garmindb.fitbitdb.fitbit_db import DaysSummary as FitBitDaysSummary
from garmindb.garmindb import GarminDb, Attributes, Activities, DailySummary, Monitoring, MonthsSummary, Sleep, YearsSummary
from garmindb.mshealthdb.analyze import Analyze as MSHealthAnalyze
from garmindb.mshealthdb.mshealth_db import DaysSummary as MSHealthDaysSummary
from garmindb.summarydb import MonthsSummary as SharedMonthsSummary


class FakeConfig:
    def __init__(self, db_params):
        self.db_params = db_params

    def get_db_params(self):
        return self.db_params


class TestAnalyze(unittest.TestCase):
    """Class for testing Analyze."""

    month_ends = [datetime.datetime(2025, 10, 30), datetime.datetime(2025, 10, 31), datetime.datetime(2025, 11, 1), datetime.datetime(2025, 11, 30)]

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_params = DbParams(db_type='sqlite', db_path=self.temp_dir.name)
        # Analyze requires a measurement system attribute to be present in the garmin db.
        garmin_db = GarminDb(self.db_params)
        Attributes.set_newer(garmin_db, 'measurement_system', 'statute')

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_summary_ignores_none_years(self):
        analyze = Analyze(FakeConfig(self.db_params), 0)
        # Blank activities rows (no start_time) yield a None year.
        Activities.insert_or_update(analyze.garmin_act_db, {'activity_id': 'blank'})
        Activities.insert_or_update(analyze.garmin_act_db, {'activity_id': 'real', 'start_time': datetime.datetime(2024, 5, 1)})
        with patch.object(Analyze, '_Analyze__calculate_year') as calculate_year:
            analyze.summary()
        calculate_year.assert_called_once_with(2024)

    def __month_values(self, db, table, col_name):
        with db.managed_session() as session:
            return {row.first_day.month: getattr(row, col_name) for row in session.query(table).all()}

    def __add_activities(self, analyze, start_times):
        for index, start_time in enumerate(start_times):
            Activities.insert_or_update(analyze.garmin_act_db, {'activity_id': str(index), 'start_time': start_time, 'distance': 10.0})

    def test_month_includes_activities_on_its_last_day(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        self.__add_activities(analyze, [
            datetime.datetime(2025, 10, 1, 0, 0), datetime.datetime(2025, 10, 5, 8, 0), datetime.datetime(2025, 10, 31, 23, 59, 59),
            datetime.datetime(2025, 11, 1, 0, 0), datetime.datetime(2025, 12, 31, 8, 0)
        ])
        analyze.summary()
        expected = {10: 3, 11: 1, 12: 1}
        self.assertEqual(self.__month_values(analyze.garmin_sum_db, MonthsSummary, 'activities'), expected)
        self.assertEqual(self.__month_values(analyze.sum_db, SharedMonthsSummary, 'activities'), expected)
        with analyze.garmin_sum_db.managed_session() as session:
            self.assertEqual(session.query(YearsSummary).one().activities, sum(expected.values()))

    def test_february_in_a_leap_year(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        self.__add_activities(analyze, [
            datetime.datetime(2024, 1, 31, 8, 0), datetime.datetime(2024, 2, 28, 8, 0), datetime.datetime(2024, 2, 29, 8, 0),
            datetime.datetime(2024, 3, 1, 0, 0)
        ])
        analyze.summary()
        self.assertEqual(self.__month_values(analyze.garmin_sum_db, MonthsSummary, 'activities'), {1: 1, 2: 2, 3: 1})

    def test_month_includes_monitoring_and_sleep_on_its_last_day(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        for day in self.month_ends:
            DailySummary.insert_or_update(analyze.garmin_db, {'day': day, 'calories_goal': 100})
            Monitoring.insert_or_update(analyze.garmin_mon_db, {
                'timestamp': day + datetime.timedelta(hours=20), 'activity_type': fitfile.fields.ActivityType.walking, 'steps': 1000
            })
            hours = 9 if (day.month, day.day) == (10, 31) else 7
            Sleep.insert_or_update(analyze.sleep_db, {'day': day, 'total_sleep': datetime.time(hours)})
        analyze.summary()
        self.assertEqual(self.__month_values(analyze.garmin_sum_db, MonthsSummary, 'steps'), {10: 2000, 11: 2000})
        self.assertEqual(self.__month_values(analyze.garmin_sum_db, MonthsSummary, 'calories_goal'), {10: 200, 11: 200})
        self.assertEqual(self.__month_values(analyze.garmin_sum_db, MonthsSummary, 'sleep_max'), {10: datetime.time(9), 11: datetime.time(7)})

    def __check_imported_steps(self, analyze, days_table, days_db):
        for day in self.month_ends:
            days_table.insert_or_update(days_db, {'day': day, 'steps': 1000})
        analyze.summary()
        self.assertEqual(self.__month_values(analyze.sumdb, SharedMonthsSummary, 'steps'), {10: 2000, 11: 2000})

    def test_fitbit_month_includes_its_last_day(self):
        analyze = FitBitAnalyze(self.db_params)
        self.__check_imported_steps(analyze, FitBitDaysSummary, analyze.fitbitdb)

    def test_mshealth_month_includes_its_last_day(self):
        analyze = MSHealthAnalyze(self.db_params)
        self.__check_imported_steps(analyze, MSHealthDaysSummary, analyze.mshealthdb)


if __name__ == "__main__":
    unittest.main(verbosity=2)
