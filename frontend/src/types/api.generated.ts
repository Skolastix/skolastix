// Fichier généré par `npm run api:types` depuis src/types/api.contract.json (backend/app/core/api/contract.py) — ne pas le modifier à la main.

export interface paths {
    "/api/auth/login/local": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["login_local_api_auth_login_local_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/login/master": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["login_master_api_auth_login_master_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/logout": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["logout_api_auth_logout_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/logout-everywhere": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["logout_everywhere_api_auth_logout_everywhere_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/oidc/callback/{provider_key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["oidc_callback_api_auth_oidc_callback__provider_key__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/oidc/login/{provider_key}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["oidc_login_api_auth_oidc_login__provider_key__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/password-reset/confirm": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["password_reset_confirm_api_auth_password_reset_confirm_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/password-reset/request": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["password_reset_request_api_auth_password_reset_request_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/password/change": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["password_change_api_auth_password_change_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/auth/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_providers_api_auth_providers_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/avatar/{db_slug}/{resource}/{record_id}/{field}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_avatar_api_avatar__db_slug___resource___record_id___field__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/exclusive-mode/lease/stale": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["mark_solve_lease_stale_api_exclusive_mode_lease_stale_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["read_health_api_health_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_administrable_databases_api_instance_admin_databases_get"];
        put?: never;
        post: operations["create_database_api_instance_admin_databases_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases/{slug}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete: operations["delete_database_api_instance_admin_databases__slug__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases/{slug}/backup": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["backup_database_api_instance_admin_databases__slug__backup_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases/{slug}/duplicate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["duplicate_database_api_instance_admin_databases__slug__duplicate_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases/{slug}/label": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put: operations["update_database_label_api_instance_admin_databases__slug__label_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases/{slug}/modules": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_database_modules_api_instance_admin_databases__slug__modules_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases/{slug}/modules/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put: operations["set_database_module_api_instance_admin_databases__slug__modules__name__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/admin/databases/{slug}/restore": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["restore_database_api_instance_admin_databases__slug__restore_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/instance/my-databases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_my_databases_api_instance_my_databases_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/llm/chat": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["chat_api_llm_chat_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/llm/docs/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["search_docs_api_llm_docs_search_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/llm/skills": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_skills_api_llm_skills_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/llm/skills/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_skill_api_llm_skills__name__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/llm/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_status_api_llm_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/push/config": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["push_config_api_push_config_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/push/subscriptions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_push_subscriptions_api_push_subscriptions_get"];
        put?: never;
        post: operations["save_push_subscription_api_push_subscriptions_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/push/subscriptions/{subscription_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete: operations["delete_push_subscription_api_push_subscriptions__subscription_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/push/test": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["send_test_notification_api_push_test_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/report/registry": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["list_reports_api_report_registry_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/report/{report_name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["generate_report_api_report__report_name__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/solver/lease/release": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["release_client_solve_lease_api_solver_lease_release_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/solver/lease/renew": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["renew_client_solve_lease_api_solver_lease_renew_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/solver/lease/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["resume_client_solve_api_solver_lease_resume_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/solver/mode": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_solver_mode_api_solver_mode_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/solver/{kind}/claim": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["claim_client_solve_api_solver__kind__claim_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/solver/{kind}/problem": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_solver_problem_api_solver__kind__problem_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/solver/{kind}/result": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["post_solver_result_api_solver__kind__result_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/timetable/courses/{course_id}/heatmap": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_course_heatmap_api_timetable_courses__course_id__heatmap_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/timetable/score": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_score_api_timetable_score_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/timetable/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_status_api_timetable_status_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/timetable/stop": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post: operations["stop_solve_api_timetable_stop_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/timetable/students/{student_id}/timetable": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["student_timetable_api_timetable_students__student_id__timetable_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ui/menus": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["get_menus_api_ui_menus_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/ui/whoami": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get: operations["whoami_api_ui_whoami_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * @description Champ binaire au format générique du produit — {filename, mime_type, data_base64}, voir
         *     models/teacher.py::photo et wizard_sts_import.py::sts_file, même objet côté frontend
         *     (components/widgets/BinaryFileField.vue).
         */
        BinaryPayload: {
            filename?: string | null;
            mime_type?: string | null;
            data_base64: string;
        };
        /** @description Suppression d'une sélection (voir architecture.md § 15.AJ). */
        BulkDeletePayload: {
            ids: number[];
        };
        /**
         * @description Appel d'une méthode d'un modèle (`/call/{method}`). Arguments positionnels et nommés : des
         *     valeurs JSON (audit SEP-3 : plus un `Any` dans le contrat) ; la méthode les reçoit telles
         *     quelles, sa signature reste son propre contrat (`db` est fourni par la route).
         */
        CallPayload: {
            args?: components["schemas"]["JsonValue"][] | null;
            kwargs?: {
                [key: string]: components["schemas"]["JsonValue"];
            } | null;
        };
        /** @description Ce que l'utilisateur regarde (ligne de contexte du panneau) : une donnée pour le prompt. */
        ChatContext: {
            screen_title?: string | null;
            record_label?: string | null;
            resource?: string | null;
            record_id?: number | null;
            /** @enum {string} */
            language?: "fr" | "en";
        };
        ChatMessage: {
            /** @enum {string} */
            role: "user" | "assistant" | "tool";
            content?: unknown | null;
            tool_calls?: {
                [key: string]: unknown;
            }[] | null;
            tool_call_id?: string | null;
            name?: string | null;
        };
        ChatPayload: {
            messages: components["schemas"]["ChatMessage"][];
            tools?: {
                [key: string]: unknown;
            }[] | null;
            context?: components["schemas"]["ChatContext"];
        };
        ClaimBody: {
            engine_version: string;
            params?: {
                [key: string]: unknown;
            };
        };
        /** @description Duplication d'une sélection (voir architecture.md § 15.AM). */
        CopyPayload: {
            ids: number[];
            default?: {
                [key: string]: unknown;
            } | null;
        };
        /**
         * @description Statut de ventilation des ressources d'un Course composé vers ses enfants — recalculé par recompute_status(), jamais saisi à la main.
         * @enum {string}
         */
        CourseDecompositionStatus: "UNVENTILATED" | "PARTIALLY_VENTILATED" | "FULLY_VENTILATED";
        /**
         * @description Statut de placement d'un Course sur la grille — recalculé par recompute_status(), jamais saisi à la main (voir status.info["readOnly"]).
         * @enum {string}
         */
        CourseStatus: "UNPLACED" | "PLACED";
        /**
         * @description Alternance de semaine d'un Course — délibérément DISTINCTE de preference.WeekType (A/B/W)
         *     plutôt qu'un simple ajout de Q à cette dernière : Q ("quinzaine à déterminer", voir
         *     attribution_week_type_auto.md) n'a de sens que pour un Course en attente de résolution
         *     A/B, jamais pour une préférence de ressource (ResourcePreference.week_type). Deux enums
         *     Python séparés, adossés à deux enums SQL déjà distincts (course_week_type_enum vs
         *     week_type_enum), rendent Q structurellement inatteignable côté préférences — y compris via
         *     le moteur de formulaire générique, qui construit ses options à partir des membres de l'enum.
         * @enum {string}
         */
        CourseWeekType: "A" | "B" | "W" | "Q";
        CreateDatabasePayload: {
            slug: string;
            admin_email: string;
            send_password_reset?: boolean;
            label?: string | null;
        };
        DatabaseLabelPayload: {
            label?: string | null;
        };
        DefaultsPayload: {
            context?: {
                [key: string]: unknown;
            };
        };
        DocsQuery: {
            query: string;
        };
        DuplicateDatabasePayload: {
            new_slug: string;
            label?: string | null;
        };
        /** @description Export d'une liste (voir architecture.md § 29, core/data_exchange/export.py). */
        ExportPayload: {
            fields: string[];
            ids?: number[] | null;
            domain?: {
                [key: string]: unknown;
            } | null;
            format?: string;
            import_compatible?: boolean;
            labels?: {
                [key: string]: string;
            } | null;
        };
        /**
         * @description Sexe d'une personne, tel que le portent les flux de l'Éducation nationale : `INDIVIDU/SEXE`
         *     du flux STS et `SEXE` des fichiers SIECLE valent `1` (masculin) ou `2` (féminin).
         *
         *     Stocké en `M`/`F` et non en `1`/`2` : la valeur reste lisible dans la base et dans l'IHM sans
         *     table de correspondance, et la traduction depuis le flux tient en une ligne à l'import. La
         *     colonne est nullable partout — le flux laisse le champ vide pour les personnels créés
         *     localement dans STS (voir FORMATS_JUSTIFICATION.md §2.4), et rien n'oblige à le renseigner.
         *
         *     Partagé par les quatre modèles de personnes (Teacher, NonTeachingStaff, Student, Parent) :
         *     un seul enum, une seule liste d'options dans les formulaires génériques.
         * @enum {string}
         */
        Gender: "M" | "F";
        JsonValue: unknown;
        LeaseBody: {
            lease_id: string;
        };
        LocalLoginPayload: {
            identifier: string;
            password: string;
        };
        MasterLoginPayload: {
            password: string;
        };
        ModuleActivationPayload: {
            active: boolean;
        };
        OnchangePayload: {
            values: {
                [key: string]: unknown;
            };
            field_changed: string;
        };
        PasswordChangePayload: {
            current_password: string;
            new_password: string;
        };
        PasswordResetConfirmPayload: {
            token: string;
            new_password: string;
        };
        PasswordResetRequestPayload: {
            identifier: string;
        };
        ReleaseBody: {
            lease_id: string;
            /** @enum {string} */
            outcome?: "failed" | "stopped" | "interrupted";
        };
        RestoreDatabasePayload: {
            confirm: string;
            file: components["schemas"]["BinaryPayload"];
        };
        ResumeBody: {
            lease_id: string;
            engine_version: string;
        };
        SolverAlreadySavedResponse: {
            /** @constant */
            status: "already_saved";
        };
        SolverClaimResponse: {
            lease_id: string;
            lease_seconds: number;
            renew_seconds: number;
        };
        SolverModeResponse: {
            /** @enum {string} */
            execution_mode: "server" | "client";
        };
        /** @description Calcul suivant d'un enchaînement (phase « salles » du pipeline « Optimiser »). */
        SolverNext: {
            /** @enum {string} */
            kind: "COURSE_PLACEMENT" | "CLASSROOM_ASSIGNMENT" | "OPTIMIZE_COURSE_PLACEMENT" | "OPTIMIZE_CLASSROOM_ASSIGNMENT";
        };
        /**
         * @description Problème d'un calcul pour le moteur du navigateur : le `Schedule` (JSON brut de serde, transmis
         *     tel quel au Worker) et la correspondance index → identifiant à renvoyer avec le résultat.
         */
        SolverProblemResponse: {
            schedule: {
                [key: string]: unknown;
            };
            id_by_index: number[];
        };
        SolverReleaseResponse: {
            /** @enum {string} */
            status: "released" | "gone";
        };
        SolverRenewResponse: {
            /** @constant */
            status: "renewed";
            lease_seconds: number;
        };
        /**
         * @description Résultat d'un calcul fait dans le navigateur (`POST /{kind}/result`, audit SEP-3 : corps typé,
         *     plus un `dict` libre). Voir `post_solver_result` pour le sens de chaque champ.
         */
        SolverResultBody: {
            schedule: {
                [key: string]: unknown;
            };
            id_by_index: number[];
            lease_id?: string | null;
            engine_version?: string | null;
            step?: number | null;
            course_ids?: number[] | null;
            soft_freeze?: boolean;
            replace_rooms_with_groups?: boolean;
            keep_lease?: boolean;
            cancelled?: boolean;
        };
        SolverResultResponse: {
            /** @enum {string} */
            status: "success" | "already_saved";
            hard_score?: number | null;
            medium_score?: number | null;
            soft_score?: number | null;
            next?: components["schemas"]["SolverNext"] | null;
        };
        SolverResumedResponse: {
            lease_id: string;
            lease_seconds: number;
            renew_seconds: number;
            /** @constant */
            status: "resumed";
            /** @enum {string} */
            kind: "COURSE_PLACEMENT" | "CLASSROOM_ASSIGNMENT" | "OPTIMIZE_COURSE_PLACEMENT" | "OPTIMIZE_CLASSROOM_ASSIGNMENT";
            params: {
                [key: string]: unknown;
            };
        };
        SubscriptionIn: {
            endpoint: string;
            keys: components["schemas"]["SubscriptionKeys"];
            label?: string | null;
            disabled_events?: string[] | null;
        };
        SubscriptionKeys: {
            p256dh: string;
            auth: string;
        };
        class_parts_ReadPayload: {
            id: number;
            partition_id: number;
            name: string;
            subject_id?: number | null;
            student_count: number;
            color: string;
            is_system_generated: boolean;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            division_id?: number | null;
            display_name?: string | null;
            group_ids?: number[] | null;
            student_ids?: number[] | null;
            student_link_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        classrooms_ReadPayload: {
            id: number;
            code: string;
            name: string;
            capacity?: number | null;
            ref_classroom_type_id?: number | null;
            parent_classroom_id?: number | null;
            school_id: number;
            site_id?: number | null;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            children_classroom_ids?: number[] | null;
            classroom_requirement_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        course_classroom_requirements_ReadPayload: {
            id: number;
            course_id: number;
            classroom_id: number;
            quantity: number;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            classroom_is_group?: boolean | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        courses_ReadPayload: {
            id: number;
            parent_id?: number | null;
            subject_id?: number | null;
            timeslot_id?: number | null;
            is_pinned: boolean;
            parent_timeslot_offset: number;
            week_type: components["schemas"]["CourseWeekType"];
            period_type_id?: number | null;
            is_co_teaching: boolean;
            duration_minutes: number;
            name?: string | null;
            memo?: unknown | null;
            is_composed: boolean;
            lock_structure: boolean;
            forbid_break_overlap: boolean;
            status: components["schemas"]["CourseStatus"];
            decomposition_status?: components["schemas"]["CourseDecompositionStatus"] | null;
            underventilated_resource_ids?: {
                [key: string]: unknown;
            } | null;
            composition_config?: {
                [key: string]: unknown;
            } | null;
            mission_id?: number | null;
            modality_id: number;
            weighting_coefficient_id: number;
            alternation_id?: number | null;
            is_excluded_from_sts: boolean;
            election_method_id?: number | null;
            family_id?: number | null;
            school_id: number;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            weighted_duration_minutes?: number | null;
            weekly_average_duration_minutes?: number | null;
            unassigned_classroom_count?: number | null;
            course_constraint_ids?: unknown[] | null;
            student_ids?: number[] | null;
            student_previews?: {
                [key: string]: unknown;
            }[] | null;
            composition_mapping?: {
                [key: string]: unknown;
            }[] | null;
            composition_mode?: number | null;
            has_heterogeneous_weighting?: boolean | null;
            is_exported_to_sts?: boolean | null;
            children_ids?: number[] | null;
            teacher_weighting_ids?: number[] | null;
            teacher_ids?: number[] | null;
            non_teaching_staff_ids?: number[] | null;
            classroom_requirement_ids?: number[] | null;
            material_ids?: number[] | null;
            division_ids?: number[] | null;
            period_ids?: number[] | null;
            class_part_ids?: number[] | null;
            group_ids?: number[] | null;
            student_adjustment_ids?: number[] | null;
            detached_student_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        divisions_ReadPayload: {
            id: number;
            code: string;
            name: string;
            student_count: number;
            color: string;
            is_excluded_from_sts: boolean;
            school_id: number;
            main_teacher_id?: number | null;
            preferred_classroom_id?: number | null;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            max_hours_per_day?: number | null;
            max_hours_per_am?: number | null;
            max_hours_per_pm?: number | null;
            late_start_days_per_week?: number | null;
            late_start_time?: string | null;
            early_end_days_per_week?: number | null;
            early_end_time?: string | null;
            max_worked_am_per_week?: number | null;
            max_worked_pm_per_week?: number | null;
            only_one_half_day_per_day?: boolean | null;
            max_gap_hours_per_week?: number | null;
            half_board_exempt?: boolean | null;
            max_site_changes_per_day?: number | null;
            max_site_changes_per_week?: number | null;
            display_name?: string | null;
            total_forecast_student_count?: number | null;
            total_computed_student_count?: number | null;
            mef_link_ids?: number[] | null;
            partition_ids?: number[] | null;
            course_ids?: number[] | null;
            student_ids?: number[] | null;
            mef_ids?: number[] | null;
            service_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        groups_ReadPayload: {
            id: number;
            name: string;
            long_name?: string | null;
            student_count: number;
            color: string;
            is_variable_size: boolean;
            is_system_generated: boolean;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            class_part_ids?: number[] | null;
            course_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        materials_ReadPayload: {
            id: number;
            code: string;
            name: string;
            quantity: number;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            course_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        non_teaching_staffs_ReadPayload: {
            id: number;
            first_name: string;
            last_name: string;
            gender?: components["schemas"]["Gender"] | null;
            role: string;
            school_id: number;
            photo?: {
                [key: string]: unknown;
            } | null;
            photo_diffusion_authorized: boolean;
            user_id?: number | null;
            document_language?: string | null;
            photo_128_version?: string | null;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            course_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        periods_ReadPayload: {
            id: number;
            period_type_id: number;
            school_id: number;
            code: string;
            name: string;
            /** Format: date */
            start_date: string;
            /** Format: date */
            end_date: string;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        teachers_ReadPayload: {
            id: number;
            user_id?: number | null;
            code: string;
            first_name?: string | null;
            last_name: string;
            max_hsa_duration_minutes: number;
            school_id: number;
            preferred_subject_id?: number | null;
            preferred_classroom_id?: number | null;
            title_id?: number | null;
            gender?: components["schemas"]["Gender"] | null;
            birth_last_name?: string | null;
            birth_date?: string | null;
            birth_city_id?: number | null;
            photo?: {
                [key: string]: unknown;
            } | null;
            photo_diffusion_authorized: boolean;
            phone?: string | null;
            phone_diffusion_authorized: boolean;
            email?: string | null;
            email_diffusion_authorized: boolean;
            address_line1?: string | null;
            address_line2?: string | null;
            address_line3?: string | null;
            address_line4?: string | null;
            address_zipcode?: string | null;
            address_city_id?: number | null;
            address_country_id?: number | null;
            epp_id?: string | null;
            is_epp: boolean;
            is_board_member: boolean;
            function_id?: number | null;
            support_id?: number | null;
            support_type_id?: number | null;
            is_temporary_support: boolean;
            support_comment?: string | null;
            degree_id?: number | null;
            administrative_group_id?: number | null;
            administrative_group_entry_date?: string | null;
            rank_id?: number | null;
            rank_entry_date?: string | null;
            step?: number | null;
            step_entry_date?: string | null;
            recruit_discipline_id?: number | null;
            affectation_mode_id?: number | null;
            affectation_date?: string | null;
            last_inspection_date?: string | null;
            last_inspection_note?: string | null;
            last_inspection_inspector_id?: number | null;
            service_mode_id?: number | null;
            document_language?: string | null;
            photo_128_version?: string | null;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            max_hours_per_day?: number | null;
            max_hours_per_am?: number | null;
            max_hours_per_pm?: number | null;
            max_presence_days_per_week?: number | null;
            max_presence_hours_per_day?: number | null;
            late_start_days_per_week?: number | null;
            late_start_time?: string | null;
            early_end_days_per_week?: number | null;
            early_end_time?: string | null;
            min_free_days_per_week?: number | null;
            min_free_half_days_per_week?: number | null;
            max_worked_am_per_week?: number | null;
            max_worked_pm_per_week?: number | null;
            only_one_half_day_per_day?: boolean | null;
            max_gap_hours_per_week?: number | null;
            half_board_exempt?: boolean | null;
            max_site_changes_per_day?: number | null;
            max_site_changes_per_week?: number | null;
            display_name?: string | null;
            discipline_duration_minutes?: number | null;
            are_duration_minutes?: number | null;
            ara_duration_minutes?: number | null;
            particular_mission_duration_minutes?: number | null;
            pacte_mission_duration_minutes?: number | null;
            other_school_duration_minutes?: number | null;
            taught_raw_duration_minutes?: number | null;
            taught_weighted_duration_minutes?: number | null;
            hsa_duration_minutes?: number | null;
            course_ids?: number[] | null;
            subject_ids?: number[] | null;
            ara_line_ids?: number[] | null;
            are_line_ids?: number[] | null;
            discipline_line_ids?: number[] | null;
            particular_mission_line_ids?: number[] | null;
            pacte_mission_line_ids?: number[] | null;
            other_school_line_ids?: number[] | null;
            grade_preference_line_ids?: number[] | null;
            incompatible_teacher_ids?: number[] | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
        timeslots_ReadPayload: {
            id: number;
            day_of_week: number;
            minutes_from_midnight: number;
            create_user_id?: number | null;
            write_user_id?: number | null;
            create_date?: string | null;
            write_date?: string | null;
            external_id?: string | null;
            display_name?: string | null;
            day_of_week_str?: string | null;
            intraday_sequence_number?: number | null;
            public_display_start_minutes_after_midnight?: number | null;
            public_display_end_minutes_after_midnight?: number | null;
            relation_names?: {
                [key: string]: unknown;
            } | null;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type BinaryPayload = components['schemas']['BinaryPayload'];
export type BulkDeletePayload = components['schemas']['BulkDeletePayload'];
export type CallPayload = components['schemas']['CallPayload'];
export type ChatContext = components['schemas']['ChatContext'];
export type ChatMessage = components['schemas']['ChatMessage'];
export type ChatPayload = components['schemas']['ChatPayload'];
export type ClaimBody = components['schemas']['ClaimBody'];
export type CopyPayload = components['schemas']['CopyPayload'];
export type CourseDecompositionStatus = components['schemas']['CourseDecompositionStatus'];
export type CourseStatus = components['schemas']['CourseStatus'];
export type CourseWeekType = components['schemas']['CourseWeekType'];
export type CreateDatabasePayload = components['schemas']['CreateDatabasePayload'];
export type DatabaseLabelPayload = components['schemas']['DatabaseLabelPayload'];
export type DefaultsPayload = components['schemas']['DefaultsPayload'];
export type DocsQuery = components['schemas']['DocsQuery'];
export type DuplicateDatabasePayload = components['schemas']['DuplicateDatabasePayload'];
export type ExportPayload = components['schemas']['ExportPayload'];
export type Gender = components['schemas']['Gender'];
export type JsonValue = components['schemas']['JsonValue'];
export type LeaseBody = components['schemas']['LeaseBody'];
export type LocalLoginPayload = components['schemas']['LocalLoginPayload'];
export type MasterLoginPayload = components['schemas']['MasterLoginPayload'];
export type ModuleActivationPayload = components['schemas']['ModuleActivationPayload'];
export type OnchangePayload = components['schemas']['OnchangePayload'];
export type PasswordChangePayload = components['schemas']['PasswordChangePayload'];
export type PasswordResetConfirmPayload = components['schemas']['PasswordResetConfirmPayload'];
export type PasswordResetRequestPayload = components['schemas']['PasswordResetRequestPayload'];
export type ReleaseBody = components['schemas']['ReleaseBody'];
export type RestoreDatabasePayload = components['schemas']['RestoreDatabasePayload'];
export type ResumeBody = components['schemas']['ResumeBody'];
export type SolverAlreadySavedResponse = components['schemas']['SolverAlreadySavedResponse'];
export type SolverClaimResponse = components['schemas']['SolverClaimResponse'];
export type SolverModeResponse = components['schemas']['SolverModeResponse'];
export type SolverNext = components['schemas']['SolverNext'];
export type SolverProblemResponse = components['schemas']['SolverProblemResponse'];
export type SolverReleaseResponse = components['schemas']['SolverReleaseResponse'];
export type SolverRenewResponse = components['schemas']['SolverRenewResponse'];
export type SolverResultBody = components['schemas']['SolverResultBody'];
export type SolverResultResponse = components['schemas']['SolverResultResponse'];
export type SolverResumedResponse = components['schemas']['SolverResumedResponse'];
export type SubscriptionIn = components['schemas']['SubscriptionIn'];
export type SubscriptionKeys = components['schemas']['SubscriptionKeys'];
export type class_parts_ReadPayload = components['schemas']['class_parts_ReadPayload'];
export type classrooms_ReadPayload = components['schemas']['classrooms_ReadPayload'];
export type course_classroom_requirements_ReadPayload = components['schemas']['course_classroom_requirements_ReadPayload'];
export type courses_ReadPayload = components['schemas']['courses_ReadPayload'];
export type divisions_ReadPayload = components['schemas']['divisions_ReadPayload'];
export type groups_ReadPayload = components['schemas']['groups_ReadPayload'];
export type materials_ReadPayload = components['schemas']['materials_ReadPayload'];
export type non_teaching_staffs_ReadPayload = components['schemas']['non_teaching_staffs_ReadPayload'];
export type periods_ReadPayload = components['schemas']['periods_ReadPayload'];
export type teachers_ReadPayload = components['schemas']['teachers_ReadPayload'];
export type timeslots_ReadPayload = components['schemas']['timeslots_ReadPayload'];
export type $defs = Record<string, never>;
export interface operations {
    login_local_api_auth_login_local_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LocalLoginPayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    login_master_api_auth_login_master_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["MasterLoginPayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    logout_api_auth_logout_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    logout_everywhere_api_auth_logout_everywhere_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    oidc_callback_api_auth_oidc_callback__provider_key__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    oidc_login_api_auth_oidc_login__provider_key__get: {
        parameters: {
            query?: {
                next?: string;
            };
            header?: never;
            path: {
                provider_key: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    password_reset_confirm_api_auth_password_reset_confirm_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PasswordResetConfirmPayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    password_reset_request_api_auth_password_reset_request_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PasswordResetRequestPayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    password_change_api_auth_password_change_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PasswordChangePayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_providers_api_auth_providers_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_avatar_api_avatar__db_slug___resource___record_id___field__get: {
        parameters: {
            query?: {
                v?: string | null;
            };
            header?: never;
            path: {
                resource: string;
                record_id: number;
                field: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    mark_solve_lease_stale_api_exclusive_mode_lease_stale_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    read_health_api_health_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_administrable_databases_api_instance_admin_databases_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    create_database_api_instance_admin_databases_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CreateDatabasePayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    delete_database_api_instance_admin_databases__slug__delete: {
        parameters: {
            query: {
                confirm: string;
            };
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    backup_database_api_instance_admin_databases__slug__backup_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    duplicate_database_api_instance_admin_databases__slug__duplicate_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DuplicateDatabasePayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    update_database_label_api_instance_admin_databases__slug__label_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DatabaseLabelPayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_database_modules_api_instance_admin_databases__slug__modules_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    set_database_module_api_instance_admin_databases__slug__modules__name__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ModuleActivationPayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    restore_database_api_instance_admin_databases__slug__restore_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                slug: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RestoreDatabasePayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_my_databases_api_instance_my_databases_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    chat_api_llm_chat_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ChatPayload"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    search_docs_api_llm_docs_search_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DocsQuery"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_skills_api_llm_skills_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_skill_api_llm_skills__name__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_status_api_llm_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    push_config_api_push_config_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_push_subscriptions_api_push_subscriptions_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    save_push_subscription_api_push_subscriptions_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SubscriptionIn"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    delete_push_subscription_api_push_subscriptions__subscription_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                subscription_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    send_test_notification_api_push_test_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    list_reports_api_report_registry_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    generate_report_api_report__report_name__get: {
        parameters: {
            query?: {
                ids?: string;
                format?: string;
                params?: string;
            };
            header?: never;
            path: {
                report_name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    release_client_solve_lease_api_solver_lease_release_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReleaseBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolverReleaseResponse"];
                };
            };
        };
    };
    renew_client_solve_lease_api_solver_lease_renew_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["LeaseBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolverRenewResponse"];
                };
            };
        };
    };
    resume_client_solve_api_solver_lease_resume_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ResumeBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolverResumedResponse"] | components["schemas"]["SolverAlreadySavedResponse"];
                };
            };
        };
    };
    get_solver_mode_api_solver_mode_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolverModeResponse"];
                };
            };
        };
    };
    claim_client_solve_api_solver__kind__claim_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                kind: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ClaimBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolverClaimResponse"];
                };
            };
        };
    };
    get_solver_problem_api_solver__kind__problem_get: {
        parameters: {
            query?: {
                school_id?: number | null;
                optimize_target?: string;
                max_compute_seconds?: number | null;
                max_no_progress_seconds?: number | null;
                course_ids?: string | null;
                soft_freeze?: boolean;
                lease?: string | null;
                preview?: boolean;
            };
            header?: never;
            path: {
                kind: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolverProblemResponse"];
                };
            };
        };
    };
    post_solver_result_api_solver__kind__result_post: {
        parameters: {
            query?: {
                school_id?: number | null;
            };
            header?: never;
            path: {
                kind: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SolverResultBody"];
            };
        };
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SolverResultResponse"];
                };
            };
        };
    };
    get_course_heatmap_api_timetable_courses__course_id__heatmap_get: {
        parameters: {
            query?: {
                school_id?: number | null;
            };
            header?: never;
            path: {
                course_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_score_api_timetable_score_get: {
        parameters: {
            query?: {
                school_id?: number | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_status_api_timetable_status_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    stop_solve_api_timetable_stop_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    student_timetable_api_timetable_students__student_id__timetable_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                student_id: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    get_menus_api_ui_menus_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    whoami_api_ui_whoami_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
}
