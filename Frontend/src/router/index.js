import { createRouter, createWebHistory } from 'vue-router'
import { auth } from '../stores/auth.js'

const LoginView = () => import('../views/LoginView.vue')
const SignupView = () => import('../views/SignupView.vue')
const ProfileView = () => import('../views/ProfileView.vue')
const GlobalSearchView = () => import('../views/GlobalSearchView.vue')
const NotificationInboxView = () => import('../views/NotificationInboxView.vue')
const CatalogView = () => import('../views/CatalogView.vue')
const OfferingWorkspaceView = () => import('../views/OfferingWorkspaceView.vue')
const QuizAttemptView = () => import('../views/student/QuizAttemptView.vue')
const StudentDashboardView = () => import('../views/student/StudentDashboardView.vue')
const StudyPlannerView = () => import('../views/student/StudyPlannerView.vue')
const FocusStudioView = () => import('../views/student/FocusStudioView.vue')
const StudentPerformanceView = () => import('../views/student/StudentPerformanceView.vue')
const StudentAttendanceView = () => import('../views/student/StudentAttendanceView.vue')
const StudentQuizAttemptsView = () => import('../views/student/StudentQuizAttemptsView.vue')
const InstructorDashboardView = () => import('../views/instructor/InstructorDashboardView.vue')
const AssessmentPlannerView = () => import('../views/instructor/AssessmentPlannerView.vue')
const QuestionBankView = () => import('../views/instructor/QuestionBankView.vue')
const QuizGradingView = () => import('../views/instructor/QuizGradingView.vue')
const AdminDashboardView = () => import('../views/admin/AdminDashboardView.vue')
const AdminOperationsView = () => import('../views/admin/AdminOperationsView.vue')
const AdminReadinessView = () => import('../views/admin/AdminReadinessView.vue')
const TeachingQueueView = () => import('../views/instructor/TeachingQueueView.vue')
const GradingCenterView = () => import('../views/instructor/GradingCenterView.vue')
const AdminSemesterPlannerView = () => import('../views/admin/AdminSemesterPlannerView.vue')
const AdminReportsView = () => import('../views/admin/AdminReportsView.vue')
const AdminManagementView = () => import('../views/admin/AdminManagementView.vue')
const NotFoundView = () => import('../views/NotFoundView.vue')
const AcademicSuiteView = () => import('../views/instructor/AcademicSuiteView.vue')
const StudentRecoveryView = () => import('../views/student/StudentRecoveryView.vue')
const DraftsView = () => import('../views/DraftsView.vue')
const WebStudioView = () => import('../views/WebStudioView.vue')
import { roleHome } from '../utils/roles.js'

const UniversityCenterView = () => import('../views/UniversityCenterView.vue')
const routes = [
  { path: "/academic-productivity", component: () => import("../views/AcademicProductivityView.vue"), meta: { roles: ["STUDENT","INSTRUCTOR","ADMIN"] } },
  { path: '/university-center', component: UniversityCenterView, meta: { roles: ['STUDENT','INSTRUCTOR','ADMIN'] } },
  { path: '/', redirect: () => roleHome(auth.state.user?.role) },
  { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
  { path: '/signup', name: 'signup', component: SignupView, meta: { public: true } },
  { path: '/profile', component: ProfileView },
  { path: '/search', component: GlobalSearchView },
  { path: '/notifications', component: NotificationInboxView },
  { path: '/catalog', component: CatalogView },
  { path: '/web-studio', component: WebStudioView },
  { path: '/drafts', component: DraftsView },
  { path: '/offerings/:offeringId', component: OfferingWorkspaceView },
  { path: '/student/dashboard', component: StudentDashboardView, meta: { roles: ['STUDENT'] } },
  { path: '/student/planner', component: StudyPlannerView, meta: { roles: ['STUDENT'] } },
  { path: '/student/focus', component: FocusStudioView, meta: { roles: ['STUDENT'] } },
  { path: '/student/performance', component: StudentPerformanceView, meta: { roles: ['STUDENT'] } },
  { path: '/student/attendance', component: StudentAttendanceView, meta: { roles: ['STUDENT'] } },
  { path: '/student/recovery', component: StudentRecoveryView, meta: { roles: ['STUDENT'] } },
  { path: '/student/quiz-attempts', component: StudentQuizAttemptsView, meta: { roles: ['STUDENT'] } },
  { path: '/student/quizzes/:quizId', component: QuizAttemptView, meta: { roles: ['STUDENT'] } },
  { path: '/instructor/dashboard', component: InstructorDashboardView, meta: { roles: ['INSTRUCTOR'] } },
  { path: '/instructor/teaching-queue', component: TeachingQueueView, meta: { roles: ['INSTRUCTOR'] } },
  { path: '/instructor/grading-center', component: GradingCenterView, meta: { roles: ['INSTRUCTOR'] } },
  { path: '/academic-suite', component: AcademicSuiteView, meta: { roles: ['INSTRUCTOR','ADMIN'] } },
  { path: '/instructor/assessment-planner', component: AssessmentPlannerView, meta: { roles: ['INSTRUCTOR'] } },
  { path: '/question-bank', component: QuestionBankView, meta: { roles: ['INSTRUCTOR', 'ADMIN'] } },
  { path: '/instructor/quizzes/:quizId/grading', component: QuizGradingView, meta: { roles: ['INSTRUCTOR', 'ADMIN'] } },
  { path: '/admin/dashboard', component: AdminDashboardView, meta: { roles: ['ADMIN'] } },
  { path: '/admin/reports', component: AdminReportsView, meta: { roles: ['ADMIN'] } },
  { path: '/admin/operations', component: AdminOperationsView, meta: { roles: ['ADMIN'] } },
  { path: '/admin/readiness', component: AdminReadinessView, meta: { roles: ['ADMIN'] } },
  { path: '/admin/semester-planner', component: AdminSemesterPlannerView, meta: { roles: ['ADMIN'] } },
  { path: '/admin/management', component: AdminManagementView, meta: { roles: ['ADMIN'] } },
  { path: '/:pathMatch(.*)*', component: NotFoundView },
]


const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  if (to.meta.public) {
    if (to.path === '/login' && auth.state.user) return roleHome(auth.state.user.role)
    return true
  }

  if (!auth.state.user) return { path: '/login', query: { redirect: to.fullPath } }

  const roles = to.meta.roles
  if (roles && !roles.includes(auth.state.user.role)) return roleHome(auth.state.user.role)

  return true
})

export default router
