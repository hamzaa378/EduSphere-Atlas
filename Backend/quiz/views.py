"""EduSphere LMS - Quiz API Views."""

from accounts.authentication import LMSJWTAuthentication
from rest_framework.views import APIView
from rest_framework.response import Response
from accounts.permissions import IsAcademicPrincipal

from .services import QuizService
from core.judge_throttle import PrincipalJudgeThrottle, PrincipalPreflightThrottle
from accounts.permissions import IsAdmin, IsInstructor, IsStudent


class NoStoreQuizAPIView(APIView):
    """Prevent browsers and intermediary caches retaining quiz answer material.

    Applies to teacher authoring endpoints as well as student question/review
    endpoints. Authorization remains enforced by each view's permission_classes.
    """

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store, max-age=0'
        response['Pragma'] = 'no-cache'
        return response


class QuizCreateView(NoStoreQuizAPIView):
    permission_classes = [IsInstructor]

    def post(self, request):
        result = QuizService.create_quiz(
            user_id=request.user.user_id,
            instructor_id=request.user.instructor_id,
            user_role=request.user.role,
            component_id=request.data.get("component_id"),
            quiz_title=request.data.get("quiz_title"),
            open_at=request.data.get("open_at"),
            close_at=request.data.get("close_at"),
            duration_minutes=request.data.get("duration_minutes"),
            max_attempts=request.data.get("max_attempts"),
            offering_id=request.data.get("offering_id"),
            randomize_questions=request.data.get("randomize_questions", "N"),
            question_draw_count=request.data.get("question_draw_count"),
        )
        return Response({"success": True, "data": result})


class QuizBatchAttachView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, quiz_id):
        from .bulk_attach import attach_questions
        return Response({'success': True, 'data': attach_questions(request.user, quiz_id, request.data)})


class QuizAssessmentReadinessView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]
    def get(self,request,quiz_id):
        return Response({'success':True,'data':QuizService.assessment_readiness(
            request.user.role,request.user.instructor_id,quiz_id)})


class QuizAuthoringLayoutView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def get(self, request, quiz_id):
        return Response({'success': True, 'data': QuizService.authoring_layout(
            request.user.role, request.user.instructor_id, quiz_id)})


class QuizOfficialPoolView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def post(self,request,quiz_id):
        if 'question_draw_count' not in request.data:
            from core.exceptions import ValidationError
            raise ValidationError('Provide a draw count or null to disable the mode.')
        return Response({'success':True,'data':QuizService.official_question_pool(
            request.user.role,request.user.instructor_id,quiz_id,
            request.data['question_draw_count'],
            dry_run=request.data.get('dry_run',True),
            acknowledge=request.data.get('acknowledge',False))})


class QuizQuestionPoolView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def get(self, request, quiz_id):
        result = QuizService.question_pool(request.user.role,request.user.instructor_id,quiz_id)
        return Response({'success':True,'data':result})

    def patch(self, request, quiz_id):
        if 'question_draw_count' not in request.data:
            from core.exceptions import ValidationError
            raise ValidationError('question_draw_count is required; use null to draw all questions.')
        result = QuizService.update_question_pool(request.user.role,request.user.instructor_id,
                                                   quiz_id,request.data['question_draw_count'])
        return Response({'success':True,'data':result})


class QuizPoolQuestionView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def delete(self, request, quiz_id, question_id):
        result=QuizService.remove_question_from_pool(request.user.role,request.user.instructor_id,
                                                     quiz_id,question_id)
        return Response({'success':True,'data':result})


class QuizListView(NoStoreQuizAPIView):
    permission_classes = [IsAcademicPrincipal]

    def get(self, request):
        result = QuizService.list_quizzes(
            request.GET.get("component_id"),
            request.user.role,
            request.user.student_id,
            request.user.instructor_id,
            offering_id=request.GET.get("offering_id"),
        )
        return Response({"success": True, "data": result})


class QuizContentView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def get(self, request, quiz_id):
        result = QuizService.quiz_content(
            user_role=request.user.role,
            student_id=request.user.student_id,
            instructor_id=request.user.instructor_id,
            quiz_id=quiz_id,
        )
        if request.user.role == 'STUDENT':
            from .privacy_guard import assert_student_quiz_payload_safe
            assert_student_quiz_payload_safe(result)
        return Response({"success": True, "data": result})


class QuizVisibilityView(NoStoreQuizAPIView):
    permission_classes = [IsInstructor | IsAdmin]

    def patch(self, request, quiz_id):
        result = QuizService.update_visibility(
            user_id=request.user.user_id,
            instructor_id=request.user.instructor_id,
            user_role=request.user.role,
            quiz_id=quiz_id,
            allow_mark_view=request.data.get("allow_mark_view"),
            allow_answer_review=request.data.get("allow_answer_review"),
        )
        return Response({"success": True, "data": result})


class QuizPendingAttemptView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def get(self, request, quiz_id):
        data = QuizService.pending_attempt(
            student_id=request.user.student_id,
            user_role=request.user.role,
            quiz_id=quiz_id,
        )
        return Response({"success": True, "data": data})


class QuizAttemptView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def post(self, request, quiz_id):
        result = QuizService.start_attempt(
            user_id=request.user.user_id,
            student_id=request.user.student_id,
            user_role=request.user.role,
            quiz_id=quiz_id,
        )
        return Response({"success": True, "data": result})


class QuizResponseView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def post(self, request, attempt_id):
        result = QuizService.submit_response(
            user_id=request.user.user_id,
            student_id=request.user.student_id,
            user_role=request.user.role,
            attempt_id=attempt_id,
            question_id=request.data.get("question_id"),
            response_text=request.data.get("response_text"),
            ordered_option_ids=request.data.get("ordered_option_ids"),
            matching_pairs=request.data.get("matching_pairs"),
            selected_option_ids=request.data.get("selected_option_ids"),
        )
        return Response({"success": True, "data": result})


class QuestionListView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def get(self, request):
        return Response(
            {
                "success": True,
                "data": QuizService.question_bank(request.user.role, request.user.instructor_id, request.user.user_id,
                                          offering_id=request.query_params.get('offering_id'),
                                          course_code=request.query_params.get('course_code')),
            }
        )


class QuestionDetailView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def get(self, request, question_id):
        return Response(
            {
                "success": True,
                "data": QuizService.question_detail(
                    request.user.role,
                    question_id,
                    request.user.instructor_id,
                    request.user.user_id,
                ),
            }
        )


class QuestionRemovalView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self,request):
        from .question_removal import delete_unused_questions
        return Response({'success':True,'data':delete_unused_questions(request.user,request.data)})


class QuestionBulkImportView(NoStoreQuizAPIView):
    """Dry-run and atomic bulk question creation; no student access."""
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request):
        from .bulk_import import run_import
        return Response({'success': True, 'data': run_import(request.user, request.data)})


class QuestionCreateView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request):
        result = QuizService.create_question(
            user_id=request.user.user_id,
            question_text=request.data.get("question_text"),
            question_type=request.data.get("question_type"),
            true_false_correct=request.data.get("true_false_correct"),
            options=request.data.get('options'),
            coding_config=request.data.get('coding_config'),
            user_role=request.user.role,
            instructor_id=request.user.instructor_id,
        )
        return Response({"success": True, "data": result})


class QuestionNumericVariantView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        return Response({'success':True, 'data':QuizService.configure_numeric_variant(
            request.user.role, question_id, request.user.instructor_id,
            request.user.user_id, request.data.get('variant_config'))})


class QuestionVariantPreviewView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        result=QuizService.preview_numeric_variants(
            request.user.role, question_id, request.user.instructor_id,
            request.user.user_id, request.data.get('variant_config'), count=3)
        return Response({'success':True,'data':result})


class QuestionReadinessView(NoStoreQuizAPIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsInstructor | IsAdmin]

    def get(self,request,question_id):
        data=QuizService.question_readiness(
            request.user.role,request.user.instructor_id,request.user.user_id,question_id)
        return Response({'success':True,'data':data})


class QuestionChoiceVariantView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        return Response({'success':True,'data':QuizService.configure_choice_variant(
            request.user.role,question_id,request.user.instructor_id,
            request.user.user_id,request.data.get('variant_config'))})


class QuestionChoiceVariantPreviewView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        return Response({'success':True,'data':QuizService.preview_choice_variants(
            request.user.role,question_id,request.user.instructor_id,
            request.user.user_id,request.data.get('variant_config'))})


class QuestionBulkTopicsView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]
    def post(self, request):
        from .bulk_topics import bulk_topics
        return Response({'success':True,'data':bulk_topics(request.user,request.data)})


class QuestionTopicView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        return Response({'success':True, 'data':QuizService.configure_question_topic(
            request.user.role, question_id, request.user.instructor_id,
            request.user.user_id, request.data.get('topic'))})


class QuestionCodingConfigView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        result = QuizService.configure_coding(
            user_role=request.user.role,
            question_id=question_id,
            config=request.data.get('coding_config'),
            instructor_id=request.user.instructor_id,
            user_id=request.user.user_id,
        )
        return Response({'success': True, 'data': result})


class QuestionCodingReferenceView(NoStoreQuizAPIView):
    throttle_classes = [PrincipalPreflightThrottle]
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        data = QuizService.preflight_coding_reference(
            user_role=request.user.role,
            question_id=question_id,
            instructor_id=request.user.instructor_id,
            user_id=request.user.user_id,
            language=request.data.get('language'),
            code=request.data.get('code'),
        )
        return Response({'success': True, 'data': data})


class StaticQuestionDuplicateView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        data = QuizService.duplicate_static_question(request.user.role, request.user.user_id,
            request.user.instructor_id, question_id, request.data.get('question_text'))
        return Response({'success': True, 'data': data}, status=201)


class CodingProblemCloneView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, question_id):
        data = QuizService.clone_coding_question(
            request.user.role, request.user.user_id,
            request.user.instructor_id, question_id,
        )
        return Response({'success': True, 'data': data}, status=201)


class CodingProblemVersionView(NoStoreQuizAPIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsInstructor | IsAdmin]

    def post(self,request,question_id):
        data=QuizService.create_coding_problem_version(
            request.user.role,request.user.user_id,request.user.instructor_id,question_id)
        return Response({'success':True,'data':data},status=201)


class CodingProblemHistoryView(NoStoreQuizAPIView):
    authentication_classes=[LMSJWTAuthentication]
    permission_classes=[IsInstructor | IsAdmin]

    def get(self,request,question_id):
        data=QuizService.coding_problem_history(
            request.user.role,request.user.instructor_id,request.user.user_id,question_id)
        return Response({'success':True,'data':data})


class QuestionOptionCreateView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request):
        result = QuizService.add_option(
            user_id=request.user.user_id,
            question_id=request.data.get("question_id"),
            option_text=request.data.get("option_text"),
            is_correct=request.data.get("is_correct"),
            option_order=request.data.get("option_order"),
            match_side=request.data.get("match_side"),
            match_key=request.data.get("match_key"),
            user_role=request.user.role,
            instructor_id=request.user.instructor_id,
        )
        return Response({"success": True, "data": result})


class AddQuestionToQuizView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request):
        result = QuizService.add_question(
            user_id=request.user.user_id,
            user_role=request.user.role,
            instructor_id=request.user.instructor_id,
            quiz_id=request.data.get("quiz_id"),
            question_id=request.data.get("question_id"),
            question_order=request.data.get("question_order"),
            question_marks=request.data.get("question_marks"),
        )
        return Response({"success": True, "data": result})


class ResponseOptionView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def post(self, request):
        result = QuizService.add_response_option(
            student_id=request.user.student_id,
            user_role=request.user.role,
            response_id=request.data.get("response_id"),
            option_id=request.data.get("option_id"),
        )
        return Response({"success": True, "data": result})


class QuizSubmitView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def post(self, request, attempt_id):
        result = QuizService.submit_attempt(
            user_id=request.user.user_id,
            student_id=request.user.student_id,
            user_role=request.user.role,
            attempt_id=attempt_id,
        )
        return Response({"success": True, "data": result})


class StudentQuizAttemptsView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def get(self, request):
        result = QuizService.student_attempts(
            student_id=request.user.student_id,
            user_role=request.user.role,
            offering_id=request.query_params.get('offering_id'),
            practice_only=str(request.query_params.get('practice_only', '')).lower() in ('1','true','y'),
        )
        return Response({"success": True, "data": result})


class QuizAttemptResultView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def get(self, request, attempt_id):
        result = QuizService.attempt_result(
            student_id=request.user.student_id,
            user_role=request.user.role,
            attempt_id=attempt_id,
        )
        return Response({"success": True, "data": result})


class QuizAttemptReviewView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def get(self, request, attempt_id):
        result = QuizService.attempt_review(
            student_id=request.user.student_id,
            user_role=request.user.role,
            attempt_id=attempt_id,
        )
        return Response({"success": True, "data": result})


class QuizGradingListView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def get(self, request, quiz_id):
        result = QuizService.instructor_grading_list(
            user_role=request.user.role,
            instructor_id=request.user.instructor_id,
            quiz_id=quiz_id,
        )
        return Response({"success": True, "data": result})


class QuizGradingDetailView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def get(self, request, attempt_id):
        result = QuizService.instructor_grading_detail(
            user_role=request.user.role,
            instructor_id=request.user.instructor_id,
            attempt_id=attempt_id,
        )
        return Response({"success": True, "data": result})

    def patch(self, request, attempt_id):
        result = QuizService.review_grading(
            user_id=request.user.user_id,
            instructor_id=request.user.instructor_id,
            user_role=request.user.role,
            attempt_id=attempt_id,
            final_marks=request.data.get("final_marks"),
            notes=request.data.get("notes"),
            question_reviews=request.data.get("question_reviews"),
            expected_revision=request.data.get("expected_revision"),
        )
        return Response({"success": True, "data": result})


class QuizGradingRetryView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, attempt_id):
        result = QuizService.retry_auto_grading(
            user_id=request.user.user_id,
            instructor_id=request.user.instructor_id,
            user_role=request.user.role,
            attempt_id=attempt_id,
        )
        return Response({"success": True, "data": result})


class QuizGradingReleaseView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request, attempt_id):
        result = QuizService.release_grading(
            user_id=request.user.user_id,
            instructor_id=request.user.instructor_id,
            user_role=request.user.role,
            attempt_id=attempt_id,
            expected_revision=request.data.get("expected_revision"),
        )
        return Response({"success": True, "data": result})


class QuestionNumericRuleView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request):
        result = QuizService.configure_numeric_rule(
            user_role=request.user.role,
            question_id=request.data.get("question_id"),
            expected_value=request.data.get("expected_value"),
            tolerance=request.data.get("tolerance", 0),
            instructor_id=request.user.instructor_id,
            user_id=request.user.user_id,
        )
        return Response({"success": True, "data": result})


class QuestionKeywordView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def post(self, request):
        result = QuizService.add_question_keyword(
            user_role=request.user.role,
            question_id=request.data.get("question_id"),
            keyword_order=request.data.get("keyword_order"),
            keyword_text=request.data.get("keyword_text"),
            instructor_id=request.user.instructor_id,
            user_id=request.user.user_id,
        )
        return Response({"success": True, "data": result})


class CodingCustomRunView(NoStoreQuizAPIView):
    throttle_classes = [PrincipalJudgeThrottle]
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def post(self, request, quiz_id, question_id):
        from .coding_judge import run_custom_code, CodingConfigurationError, JudgeUnavailable
        from core.exceptions import ValidationError, BusinessRuleError
        from .repository import get_quiz_content_rows
        # Content service is the authoritative enrollment/access gate.
        content = QuizService.quiz_content(
            user_role=request.user.role, student_id=request.user.student_id,
            instructor_id=request.user.instructor_id, quiz_id=quiz_id)
        questions = content.get('questions', [])
        selected = next((q for q in questions if int(q['question_id']) == question_id), None)
        if not selected or selected.get('question_type') != 'CODING':
            raise ValidationError('Coding question is not available in this quiz.')
        language = request.data.get('language')
        if language not in selected.get('coding_languages', []):
            raise ValidationError('Language not enabled for this question.')
        # An active attempt must exist; do not allow running after submission.
        attempt_id = content.get('attempt_id')
        from .repository import get_attempt
        attempt = get_attempt(int(attempt_id)) if attempt_id else None
        if not attempt or attempt.get('submitted_at') or int(attempt['student_id']) != int(request.user.student_id):
            raise ValidationError('Only active quiz attempts can run code.')
        try:
            if selected.get('assessment_mode') in ('python_function','ruby_function','sqlite_select'):
                from .coding_judge import run_structured_example
                config={'assessment_mode':selected['assessment_mode'],'languages':selected['coding_languages']}
                if 'function_signature' in selected: config['function_signature']=selected['function_signature']
                result=run_structured_example(config,language,request.data.get('code'),request.data.get('input',''),debug=request.data.get('debug') is True)
                return Response({'success':True,'data':result})
            result = run_custom_code(language, request.data.get('code'), request.data.get('input', ''),
                                     debug=request.data.get('debug') is True,
                                     breakpoints=request.data.get('breakpoints'))
        except CodingConfigurationError as exc:
            raise ValidationError(str(exc)) from exc
        except JudgeUnavailable as exc:
            raise BusinessRuleError(str(exc)) from exc
        return Response({'success':True,'data':result})


class QuizIntegrityEventView(NoStoreQuizAPIView):
    """Authenticated event intake; never used to determine marks or deadlines."""
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent]

    def post(self, request, attempt_id):
        from .integrity import record_integrity_event
        result = record_integrity_event(
            user_id=request.user.user_id, student_id=request.user.student_id,
            attempt_id=attempt_id, kind=request.data.get('kind'),
            event_id=request.data.get('event_id'), question_id=request.data.get('question_id'))
        return Response({'success': True, 'data': result})


class QuizIntegritySummaryView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor | IsAdmin]

    def get(self, request, attempt_id):
        from .integrity import instructor_integrity_summary
        result = instructor_integrity_summary(request.user.role, request.user.instructor_id, attempt_id)
        return Response({'success': True, 'data': result})


class QuizLanguagesView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]

    def get(self, request):
        from .coding_judge import LANGUAGE_CATALOG
        # Language installation is trusted server configuration, not supplied by callers.
        return Response({'success': True, 'data': [
            {'code': lang['code'], 'label': lang['label'], 'execution': lang['execution']}
            for lang in LANGUAGE_CATALOG
        ]})


class QuizRandomizationView(NoStoreQuizAPIView):
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsInstructor]

    def patch(self, request, quiz_id):
        result = QuizService.question_randomization(
            request.user.instructor_id, request.user.role, quiz_id,
            request.data.get('randomize_questions'))
        return Response({'success': True, 'data': result})


class StudioScratchRunView(NoStoreQuizAPIView):
    """Authenticated scratch IDE only. No course, attempt or assignment writes.

    Uses exactly the existing trusted, network-disabled, resource-limited Docker
    judge path. It never accepts a container image or command from a client.
    """
    authentication_classes = [LMSJWTAuthentication]
    permission_classes = [IsStudent | IsInstructor | IsAdmin]
    throttle_classes = [PrincipalJudgeThrottle]

    def post(self, request):
        from .coding_judge import run_custom_code, CodingConfigurationError, JudgeUnavailable
        from core.exceptions import ValidationError, BusinessRuleError

        if not isinstance(request.data, dict):
            raise ValidationError('Expected a JSON object.')
        language = request.data.get('language')
        code = request.data.get('code')
        stdin = request.data.get('input', '')
        debug = request.data.get('debug', False)
        if type(debug) is not bool:
            raise ValidationError('Debug must be a boolean.')
        if not isinstance(language, str) or not isinstance(code, str):
            raise ValidationError('Provide a language and source code.')
        try:
            # Client chooses only from trusted profiles; it never supplies image IDs.
            profile = request.data.get('runtime_profile', 'standard')
            if profile not in ('standard', 'data-science', 'teaching-libraries') or type(profile) is not str:
                raise ValidationError('Unsupported runtime profile.')
            result = run_custom_code(language, code, stdin,
                                     debug=debug,
                                     breakpoints=request.data.get('breakpoints') if debug else None,
                                     runtime_profile=profile)
        except CodingConfigurationError as exc:
            raise ValidationError(str(exc)) from exc
        except JudgeUnavailable as exc:
            raise BusinessRuleError(str(exc)) from exc
        return Response({'success': True, 'data': result})
