"""The shards of the image E2E: each runs on its own runner from the same image artifact and must
stay under 10 minutes (`.github/workflows/image.yml`, job `e2e`, `matrix.shard`).

A test that is in no shard fails the collection of a sharded run, so a new journey cannot be left
out of the CI by forgetting to list it here."""

SHARDS: dict[str, tuple[str, ...]] = {
    "smoke-install": (
        "test_stack_is_ready_after_up_wait",
        "test_container_runs_as_uid_1000_with_read_only_root",
        "test_volumes_are_distinct_and_writable",
        "test_no_outbound_request_on_fresh_install",
        "test_egress_watch_detects_tcp_http_and_dns",
        "test_root_serves_the_spa_index",
        "test_m1a_headless_config_apply_declarative_idempotent",
        "test_m1a_headless_install_to_first_chapter_in_kavita",
    ),
    "redeploy": ("test_redeploy_recreates_container_without_loss",),
    "redeploy-export": ("test_redeploy_during_running_export_finishes_without_open_intent",),
    "detach-exits": ("test_detach_restores_suwayomi_updates_and_leaves_files",),
    "exits-live-roots": ("test_exits_work_after_target_add_on_the_running_server",),
    "detach-exclusion": (
        "test_detach_removes_the_exclusion_shelfhold_placed_and_keeps_the_administrator_s",
    ),
    "name-collision": ("test_two_series_with_one_title_wait_for_a_name_then_export",),
    "name-foreign": ("test_name_taken_by_a_series_of_another_source_in_kavita_waits_for_a_name",),
    # M1b (L30): one journey per runner, each under 10 minutes
    "m1b-family": ("test_m1b_family_shelf_journey",),
    "m1b-safeguard": ("test_m1b_safeguard_journey",),
    "m1b-wake": ("test_m1b_piloted_wake_journey",),
    "m1b-backup": ("test_m1b_backup_restore_other_path_journey",),
    "m1b-ui-login": ("test_m1b_ui_login_service_account_journey",),
    "m1b-purge": ("test_m1b_purge_journey",),
    "m1b-rollback": (
        "test_rollback_after_lazy_format_migration_no_loss",
        "test_rollback_reads_m1b_sentinel_without_field_loss",
        "test_rollback_adoption_clears_restored_behind",
        "test_rollback_with_a_work_tombstone_starts_the_previous_release",
    ),
    # M2 (L32): one journey per runner
    "m2-import": ("test_m2_import_folder_journey",),
    "m2-age": ("test_m2_epub_age_only_adult_library_journey",),
    "m2-gutenberg": ("test_m2_gutenberg_to_kavita_books_journey",),
    "m2-encyclopedia": ("test_m2_wikisource_attribution_journey",),
    "m2-opds": ("test_m2_opds_anti_echo_journey",),
    "m2-lncrawl": ("test_m2_lncrawl_neutralized_journey",),
    "m2-tree": ("test_m2_suwayomi_tree_journey",),
    # M3 (L57): one journey per runner. The two that drive a browser (`m3-first-book`,
    # `m3-themes`) install Playwright's Chromium in the job (image.yml)
    "m3-first-book": ("test_first_book_under_10_minutes",),
    "m3-parental": ("test_parental_control_end_to_end",),
    "m3-request": ("test_m3_request_journey",),
    "m3-rename": ("test_m3_rename_warning_journey",),
    "m3-detach": ("test_m3_detach_journey",),
    "m3-unreachable": ("test_m3_kavita_unreachable_action_journey",),
    "m3-themes": ("test_key_screens_snapshot_per_theme",),
    # M4 (L44): one journey per runner.
    "m4-fanout": ("test_m4_journey_manga_shelf_kavita_and_native_folder",),
    "m4-progress": ("test_m4_journey_progress_both_ways",),
    "m4-rename": ("test_m4_journey_rename_keeps_each_member_progress",),
    "m4-hash": ("test_m4_journey_hash_vectors_green",),
    # M5 (L24): one journey per runner. Those that drive a browser (`m5-excerpt`, `m5-epub-script`,
    # `m5-lite`, `m5-offline`) install Playwright's Chromium in the job (image.yml)
    "m5-excerpt": ("test_m5_journey_read_excerpt_without_export",),
    "m5-epub-script": ("test_m5_journey_epub_script_blocked",),
    "m5-koreader": ("test_m5_journey_koreader_sync",),
    "m5-lite": ("test_m5_journey_lite_without_javascript",),
    "m5-offline": ("test_m5_journey_offline_eviction",),
    "m5-oidc": ("test_m5_journey_oidc_login",),
    # M6 (L05): the companion of the isolated plugins, on the stack's own compose
    "m6-plugin-runner": (
        "test_the_compose_of_the_stack_starts_the_companion_and_it_sees_nothing_of_the_core",
        "test_the_core_runs_a_plugin_in_the_companion_and_the_plugin_sees_nothing",
        "test_a_plugin_cannot_write_in_the_socket_folder_nor_take_the_socket_over",
        "test_the_kit_in_isolated_mode_passes_for_a_shipped_plugin_in_the_companion",
        "test_what_a_plugin_started_and_abandoned_is_killed_with_its_connection",
        "test_a_plugin_cannot_change_a_mode_nor_leave_its_group",
        "test_a_process_that_changes_its_pid_dies_with_the_connection_and_leaves_no_zombie",
    ),
    # M6 (L27): one journey per runner.
    "m6-example-plugin": ("test_m6_journey_example_plugin_from_signed_index_isolated",),
    "m6-index-rollback": ("test_m6_journey_index_rollback_refused",),
    "m6-plugin-crash": ("test_m6_journey_plugin_crash_host_survives",),
    "m6-sdk-wheel": ("test_m6_journey_sdk_wheel_alone",),
    "m6-tracker-child": ("test_m6_journey_tracker_refused_to_child",),
    "m6-kobo-sync": ("test_m6_journey_kobo_sync",),
    # R6 (L91): the assistant, the readers it connects and their shelf, on the bench's Kavita
    "r6-assistant": ("test_r6_journey_the_assistant_connects_a_reader_and_its_shelf",),
    # M6 (L92): the shelves step of the journey, its one click and the series it files.
    "l92-shelves": ("test_l92_the_shelves_step_files_the_series_on_the_shelf_it_links",),
}
