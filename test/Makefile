#
# This Makefile automates running tests for the project.
#

PROJECT_BASE ?= $(CURDIR)/../.
export VENV=$(PROJECT_BASE)/.venv

include $(PROJECT_BASE)/defines.mk


DB_TEST_GROUPS=garmin_db activities_db multisport_activity monitoring_db garmin_summary_db summary_db
DB_OBJECTS_TEST_GROUPS=garmin_db_objects climbing_split sleep_json lifestyle_logging_json activity_types activity_json device_used
FIT_FILE_TEST_GROUPS=activity_fit_file fit_message_order hrv_fit_file metrics_fit_file monitoring_fit_file skin_temp_fit_file sleep_disruptions_fit_file sleep_fit_file unknown_fit_file
FILE_PARSE_TEST_GROUPS=tcx_loop tcx_file profile_file
OUTPUT_TEST_GROUPS=progress simple_output
DOWNLOAD_TEST_GROUPS=download download_auth_adapter
ALL_TEST_GROUPS=$(DB_TEST_GROUPS) $(DB_OBJECTS_TEST_GROUPS) $(FILE_PARSE_TEST_GROUPS) $(FIT_FILE_TEST_GROUPS) $(OUTPUT_TEST_GROUPS) $(DOWNLOAD_TEST_GROUPS)
MANUAL_TEST_GROUPS=copy
BASE_TESTGROUP=config module_versions
TEST_GROUPS=$(DB_TEST_GROUPS) $(DB_OBJECTS_TEST_GROUPS) $(FILE_PARSE_TEST_GROUPS) $(FIT_FILE_TEST_GROUPS) $(MANUAL_TEST_GROUPS) $(BASE_TESTGROUP) $(OUTPUT_TEST_GROUPS) $(DOWNLOAD_TEST_GROUPS)

#
# Over all targets
#
all: $(ALL_TEST_GROUPS)

db: $(DB_TEST_GROUPS)

manual: $(MANUAL_TEST_GROUPS)

file_parse: $(FILE_PARSE_TEST_GROUPS)

fit_file: $(FIT_FILE_TEST_GROUPS)

db_objects: $(DB_OBJECTS_TEST_GROUPS)

verify_commit: module_versions $(DOWNLOAD_TEST_GROUPS) db_objects fit_file $(OUTPUT_TEST_GROUPS)

clean:
	echo "Cleaning test"
	rm -f *.pyc
	rm -f *.log
	rm -f *.txt
	rm -rf __pycache__

#
# Targets for testing smaller slices of functionality.
#
$(TEST_GROUPS):
	$(PYTHON_PATH) test_$@.py

test_%:
	echo $(PROJECT_BASE)
	$(PYTHON_PATH) -m unittest -v $@

.PHONY: all db file_parse db_objects clean
