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
from garmindb.garmindb import GarminDb, Attributes, Activities, DailySummary, DaysSummary, Monitoring, MonitoringIntensity, MonthsSummary, Sleep, Stress
from garmindb.garmindb import WeeksSummary, YearsSummary
from garmindb.mshealthdb.analyze import Analyze as MSHealthAnalyze
from garmindb.mshealthdb.mshealth_db import DaysSummary as MSHealthDaysSummary
from garmindb.summarydb import DaysSummary as SharedDaysSummary, MonthsSummary as SharedMonthsSummary, YearsSummary as SharedYearsSummary


class FakeConfig:
    def __init__(self, db_params):
        self.db_params = db_params

    def get_db_params(self):
        return self.db_params


class TestAnalyze(unittest.TestCase):
    """Class for testing Analyze."""

    daily_values = ('steps', 'floors', 'intensity_time', 'rhr_avg', 'stress_avg')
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

    def __add_days(self, analyze, daily_steps, monitoring_steps):
        for day in self.month_ends:
            DailySummary.insert_or_update(analyze.garmin_db, {
                'day': day, 'steps': daily_steps, 'rhr': 50, 'stress_avg': 30, 'floors_up': 5, 'moderate_activity_time': datetime.time(0, 30)
            })
            Monitoring.insert_or_update(analyze.garmin_mon_db, {
                'timestamp': day + datetime.timedelta(hours=20), 'activity_type': fitfile.fields.ActivityType.walking, 'steps': monitoring_steps
            })

    def test_months_and_years_prefer_the_daily_summary(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        self.__add_days(analyze, 1000, 600)
        analyze.summary()
        for db, tables in (
            (analyze.garmin_sum_db, (DaysSummary, MonthsSummary, YearsSummary)),
            (analyze.sum_db, (SharedDaysSummary, SharedMonthsSummary, SharedYearsSummary))
        ):
            with db.managed_session() as session:
                for table in tables:
                    row = session.query(table).first()
                    days = {'days_summary': 1, 'months_summary': 2, 'years_summary': 4}[table.__tablename__]
                    with self.subTest(db=db.db_name, table=table.__tablename__):
                        self.assertEqual({col_name: getattr(row, col_name) for col_name in self.daily_values}, {
                            'steps': 1000 * days, 'floors': 5 * days, 'intensity_time': datetime.time(days // 2, 30 * days % 60), 'rhr_avg': 50, 'stress_avg': 30
                        })

    def __add_monitoring_days(self, analyze):
        for day in self.month_ends:
            timestamp = day + datetime.timedelta(hours=20)
            Monitoring.insert_or_update(analyze.garmin_mon_db, {
                'timestamp': timestamp, 'activity_type': fitfile.fields.ActivityType.walking, 'steps': 600
            })
            MonitoringIntensity.insert_or_update(analyze.garmin_mon_db, {
                'timestamp': timestamp, 'moderate_activity_time': datetime.time(0, 10), 'vigorous_activity_time': datetime.time(0, 5)
            })
            Stress.insert_or_update(analyze.garmin_db, {'timestamp': timestamp, 'stress': 40})

    def __check_periods(self, analyze, col_name, expected):
        """Check the value of 30 October 2025, the week (with 3 of the days), the month (2 days) and the year (4 days) that it is in."""
        with analyze.garmin_sum_db.managed_session() as session:
            for table, time_col, first_day, value in zip(
                (DaysSummary, WeeksSummary, MonthsSummary, YearsSummary), ('day', 'first_day', 'first_day', 'first_day'),
                ((10, 30), (10, 29), (10, 1), (1, 1)), expected
            ):
                with self.subTest(table=table.__tablename__, col_name=col_name):
                    row = session.query(table).filter(getattr(table, time_col) == datetime.datetime(2025, *first_day)).one()
                    self.assertEqual(getattr(row, col_name), value)

    def __check_monitoring_values(self, analyze):
        analyze.summary()
        self.__check_periods(analyze, 'steps', (600, 1800, 1200, 2400))
        self.__check_periods(analyze, 'stress_avg', (40, 40, 40, 40))
        self.__check_periods(analyze, 'intensity_time', (datetime.time(0, 20), datetime.time(1), datetime.time(0, 40), datetime.time(1, 20)))
        self.__check_periods(analyze, 'moderate_activity_time', (datetime.time(0, 10), datetime.time(0, 30), datetime.time(0, 20), datetime.time(0, 40)))
        self.__check_periods(analyze, 'vigorous_activity_time', (datetime.time(0, 5), datetime.time(0, 15), datetime.time(0, 10), datetime.time(0, 20)))

    def test_summaries_without_a_daily_summary(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        self.__add_monitoring_days(analyze)
        self.__check_monitoring_values(analyze)

    def test_summaries_with_an_empty_daily_summary(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        self.__add_monitoring_days(analyze)
        for day in self.month_ends:
            DailySummary.insert_or_update(analyze.garmin_db, {'day': day})
        self.__check_monitoring_values(analyze)

    def test_no_intensity_time_in_the_daily_summary_is_a_value(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        self.__add_monitoring_days(analyze)
        for day in self.month_ends:
            DailySummary.insert_or_update(analyze.garmin_db, {'day': day, 'steps': 1000})
        analyze.summary()
        self.__check_periods(analyze, 'intensity_time', (datetime.time.min,) * 4)

    def test_stress_ignores_days_without_enough_data(self):
        analyze = Analyze(FakeConfig(self.db_params), 0, simple_output=True)
        self.__add_monitoring_days(analyze)
        # Garmin Connect gives -1 or -2 when there is not enough data.
        for day, stress in zip(self.month_ends, (30, -1, -2, 30)):
            DailySummary.insert_or_update(analyze.garmin_db, {'day': day, 'steps': 1000, 'stress_avg': stress})
        analyze.summary()
        self.__check_periods(analyze, 'stress_avg', (30, 30, 30, 30))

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
