import React, { useState, useEffect, useRef } from 'react';
import { 
  Activity, Play, Pause, RefreshCw, Trash2, Search, Plus, X, 
  Settings, Users, Briefcase, Server, ListFilter, AlertTriangle, 
  Terminal, Shield, CheckCircle, Clock, ChevronRight, LogOut, Loader2,
  Database, Mail, Cpu, BarChart3, HelpCircle
} from 'lucide-react';
import { 
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  PieChart, Pie, Cell, BarChart, Bar, Legend
} from 'recharts';
import axios from 'axios';

// API client setup
const API_URL = 'http://localhost:8000/api/v1';
const WS_URL = 'ws://localhost:8000/api/v1/ws/dashboard';

interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
}

interface Organization {
  id: string;
  name: string;
}

interface Project {
  id: string;
  name: string;
  description?: string;
}

interface Queue {
  id: string;
  name: string;
  priority: number;
  concurrency_limit: number;
  retry_policy_id?: string;
  is_paused: boolean;
}

interface RetryPolicy {
  id: string;
  name: string;
  strategy: string;
  max_retries: number;
  base_delay_seconds: number;
  max_delay_seconds: number;
}

interface Job {
  id: string;
  queue_id: string;
  name: string;
  status: string;
  payload: any;
  priority: number;
  retry_count: number;
  max_retries: number;
  run_at: string;
  parent_job_id?: string;
  created_at: string;
  updated_at: string;
}

interface DLQEntry {
  id: string;
  job_id: string;
  queue_id: string;
  failed_at: string;
  error_message?: string;
  stack_trace?: string;
  payload: any;
  status: string;
}

export default function App() {
  // Auth state
  const [token, setToken] = useState<string | null>(localStorage.getItem('token'));
  const [user, setUser] = useState<User | null>(null);
  
  // Registration & Login states
  const [isRegistering, setIsRegistering] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [authError, setAuthError] = useState('');
  const [authLoading, setAuthLoading] = useState(false);

  // App data states
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [currentOrg, setCurrentOrg] = useState<Organization | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [currentProject, setCurrentProject] = useState<Project | null>(null);
  const [queues, setQueues] = useState<Queue[]>([]);
  const [retryPolicies, setRetryPolicies] = useState<RetryPolicy[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [dlqEntries, setDlqEntries] = useState<DLQEntry[]>([]);
  const [batches, setBatches] = useState<any[]>([]);
  const [selectedBatchDetails, setSelectedBatchDetails] = useState<any>(null);
  
  // Navigation & UI controls
  const [activeTab, setActiveTab] = useState<'dashboard' | 'projects' | 'jobs' | 'dlq' | 'metrics'>('dashboard');
  const [wsConnected, setWsConnected] = useState(false);
  const [metrics, setMetrics] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  // Form modals state
  const [showOrgModal, setShowOrgModal] = useState(false);
  const [newOrgName, setNewOrgName] = useState('');
  const [showProjectModal, setShowProjectModal] = useState(false);
  const [newProjectName, setNewProjectName] = useState('');
  const [newProjectDesc, setNewProjectDesc] = useState('');
  const [showQueueModal, setShowQueueModal] = useState(false);
  const [newQueueName, setNewQueueName] = useState('');
  const [newQueuePriority, setNewQueuePriority] = useState(1);
  const [newQueueConcurrency, setNewQueueConcurrency] = useState(5);
  const [newQueuePolicyId, setNewQueuePolicyId] = useState('');
  const [showPolicyModal, setShowPolicyModal] = useState(false);
  const [newPolicyName, setNewPolicyName] = useState('');
  const [newPolicyStrategy, setNewPolicyStrategy] = useState('exponential');
  const [newPolicyMaxRetries, setNewPolicyMaxRetries] = useState(3);
  const [newPolicyBaseDelay, setNewPolicyBaseDelay] = useState(5);
  const [newPolicyMaxDelay, setNewPolicyMaxDelay] = useState(60);

  // Batch creation states
  const [showBatchModal, setShowBatchModal] = useState(false);
  const [newBatchName, setNewBatchName] = useState('');
  const [newBatchJobs, setNewBatchJobs] = useState<any[]>([
    { queue_id: '', name: 'http_request', payload: { url: 'https://httpbin.org/post', method: 'POST', body: {} }, priority: 0 }
  ]);

  // Job creation form
  const [showJobModal, setShowJobModal] = useState(false);
  const [jobTypeName, setJobTypeName] = useState('http_request');
  const [jobQueueId, setJobQueueId] = useState('');
  const [jobPriority, setJobPriority] = useState(0);
  const [jobDelaySec, setJobDelaySec] = useState(0);
  const [jobParentId, setJobParentId] = useState('');
  // HTTP payload fields
  const [httpUrl, setHttpUrl] = useState('https://httpbin.org/delay/2');
  const [httpMethod, setHttpMethod] = useState('GET');
  const [httpBody, setHttpBody] = useState('{}');
  // Comp payload fields
  const [compIter, setCompIter] = useState(5);
  const [compSleep, setCompSleep] = useState(500);
  // Email payload fields
  const [emailTo, setEmailTo] = useState('user@example.com');
  const [emailSubject, setEmailSubject] = useState('System Alert');
  const [emailFailRate, setEmailFailRate] = useState(0.0);

  // Job logs Drawer
  const [selectedJobDetails, setSelectedJobDetails] = useState<any>(null);
  const [showJobDrawer, setShowJobDrawer] = useState(false);
  const [drawerLogs, setDrawerLogs] = useState<any[]>([]);

  // Search/Filters states
  const [jobStatusFilter, setJobStatusFilter] = useState('all');
  const [jobSearchQuery, setJobSearchQuery] = useState('');

  // Refs for WebSockets
  const wsRef = useRef<WebSocket | null>(null);

  // Set auth header helper
  const api = axios.create({
    baseURL: API_URL
  });

  api.interceptors.request.use(config => {
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  });

  // Handle Auth changes
  useEffect(() => {
    if (token) {
      localStorage.setItem('token', token);
      fetchUserProfile();
      fetchOrganizations();
    } else {
      localStorage.removeItem('token');
      setUser(null);
    }
  }, [token]);

  // Handle Org changes -> fetch projects
  useEffect(() => {
    if (currentOrg) {
      fetchProjects(currentOrg.id);
    } else {
      setProjects([]);
      setCurrentProject(null);
    }
  }, [currentOrg]);

  // Handle Project changes -> fetch queues, retry policies, jobs, dlq
  useEffect(() => {
    if (currentProject) {
      fetchProjectData();
      // Setup WebSockets
      setupWebSocket();
    } else {
      setQueues([]);
      setRetryPolicies([]);
      setJobs([]);
      setDlqEntries([]);
    }
  }, [currentProject]);

  // WebSocket lifecycle
  const setupWebSocket = () => {
    if (wsRef.current) {
      wsRef.current.close();
    }

    if (!currentProject) return;

    try {
      const ws = new WebSocket(WS_URL);
      wsRef.current = ws;

      ws.onopen = () => {
        setWsConnected(true);
        console.log('WebSocket connection established.');
      };

      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        
        // Handle pong heartbeat verification
        if (msg.type === 'pong') return;
        
        // Process message types
        const channel = msg.channel;
        const payload = msg.data;
        
        if (channel === 'job_updates') {
          // If update is for currently selected project
          if (payload.project_id === currentProject.id) {
            // Trigger refresh on metrics and jobs
            fetchProjectDataSilent();
            
            // If log drawer is open and matches this job, refresh details
            if (selectedJobDetails && selectedJobDetails.id === payload.job_id) {
              fetchJobDetails(payload.job_id);
            }
          }
        } else if (channel === 'job_logs') {
          if (selectedJobDetails && selectedJobDetails.id === payload.job_id) {
            setDrawerLogs(prev => [...prev, {
              id: Math.random().toString(),
              log_level: payload.level,
              message: payload.message,
              timestamp: new Date().toISOString()
            }]);
          }
        } else if (channel === 'worker_heartbeats') {
          // Refresh metrics/worker list
          fetchProjectDataSilent();
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        console.log('WebSocket connection closed. Retrying in 10s...');
        setTimeout(() => {
          if (token && currentProject) setupWebSocket();
        }, 10000);
      };

      ws.onerror = (err) => {
        setWsConnected(false);
        console.error('WebSocket error:', err);
      };
    } catch (e) {
      console.error(e);
    }
  };

  // Cleanup WebSockets on unmount
  useEffect(() => {
    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  // Fetch initial profile
  const fetchUserProfile = async () => {
    try {
      const res = await api.get('/auth/me');
      setUser(res.data);
    } catch (err) {
      handleAuthError(err);
    }
  };

  const fetchOrganizations = async () => {
    try {
      const res = await api.get('/organizations');
      setOrganizations(res.data);
      if (res.data.length > 0 && !currentOrg) {
        setCurrentOrg(res.data[0]);
      }
    } catch (err) {
      console.error('Error fetching organizations:', err);
    }
  };

  const fetchProjects = async (orgId: string) => {
    try {
      const res = await api.get(`/organizations/${orgId}/projects`);
      setProjects(res.data);
      if (res.data.length > 0 && !currentProject) {
        setCurrentProject(res.data[0]);
      }
    } catch (err) {
      console.error('Error fetching projects:', err);
    }
  };

  const fetchProjectData = async () => {
    if (!currentProject) return;
    setLoading(true);
    try {
      await fetchProjectDataSilent();
    } finally {
      setLoading(false);
    }
  };

  // Refresh data without show page loading screen
  const fetchProjectDataSilent = async () => {
    if (!currentProject) return;
    try {
      const id = currentProject.id;
      
      const [queuesRes, policiesRes, jobsRes, dlqRes, metricsRes, batchesRes] = await Promise.all([
        api.get(`/projects/${id}/queues`),
        api.get(`/projects/${id}/retry-policies`),
        api.get(`/projects/${id}/jobs?limit=50&status=${jobStatusFilter === 'all' ? '' : jobStatusFilter}&search=${jobSearchQuery}`),
        api.get(`/projects/${id}/dlq`),
        api.get(`/projects/${id}/metrics`),
        api.get(`/projects/${id}/batches`)
      ]);
      
      setQueues(queuesRes.data);
      setRetryPolicies(policiesRes.data);
      setJobs(jobsRes.data);
      setDlqEntries(dlqRes.data);
      setMetrics(metricsRes.data);
      setBatches(batchesRes.data);
      
      // Auto populate first queue in job modal
      if (queuesRes.data.length > 0 && !jobQueueId) {
        setJobQueueId(queuesRes.data[0].id);
      }
    } catch (err) {
      console.error('Silent refresh failed:', err);
    }
  };

  // Trigger silent refresh on filter change
  useEffect(() => {
    if (currentProject) {
      fetchProjectDataSilent();
    }
  }, [jobStatusFilter, jobSearchQuery]);

  const handleAuthError = (err: any) => {
    if (err.response && err.response.status === 401) {
      setToken(null);
      localStorage.removeItem('token');
    }
  };

  // Register Handler
  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setAuthError('');
    try {
      await axios.post(`${API_URL}/auth/register`, {
        email,
        password,
        full_name: fullName
      });
      // Immediately log in
      const res = await axios.post(`${API_URL}/auth/login`, { email, password });
      setToken(res.data.access_token);
    } catch (err: any) {
      setAuthError(err.response?.data?.detail || 'Registration failed. Try again.');
    } finally {
      setAuthLoading(false);
    }
  };

  // Login Handler
  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setAuthError('');
    try {
      const res = await axios.post(`${API_URL}/auth/login`, { email, password });
      setToken(res.data.access_token);
    } catch (err: any) {
      setAuthError(err.response?.data?.detail || 'Incorrect credentials. Try again.');
    } finally {
      setAuthLoading(false);
    }
  };

  // Form submits
  const handleCreateOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await api.post('/organizations', { name: newOrgName });
      setOrganizations(prev => [...prev, res.data]);
      setCurrentOrg(res.data);
      setShowOrgModal(false);
      setNewOrgName('');
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to create organization');
    }
  };

  const handleCreateProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentOrg) return;
    try {
      const res = await api.post(`/organizations/${currentOrg.id}/projects`, {
        name: newProjectName,
        description: newProjectDesc
      });
      setProjects(prev => [...prev, res.data]);
      setCurrentProject(res.data);
      setShowProjectModal(false);
      setNewProjectName('');
      setNewProjectDesc('');
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to create project');
    }
  };

  const handleCreateQueue = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentProject) return;
    try {
      const payload: any = {
        name: newQueueName,
        priority: Number(newQueuePriority),
        concurrency_limit: Number(newQueueConcurrency),
      };
      if (newQueuePolicyId) {
        payload.retry_policy_id = newQueuePolicyId;
      }
      
      const res = await api.post(`/projects/${currentProject.id}/queues`, payload);
      setQueues(prev => [...prev, res.data]);
      setShowQueueModal(false);
      setNewQueueName('');
      setNewQueuePriority(1);
      setNewQueueConcurrency(5);
      setNewQueuePolicyId('');
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to create queue');
    }
  };

  const handleCreatePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentProject) return;
    try {
      const res = await api.post(`/projects/${currentProject.id}/retry-policies`, {
        name: newPolicyName,
        strategy: newPolicyStrategy,
        max_retries: Number(newPolicyMaxRetries),
        base_delay_seconds: Number(newPolicyBaseDelay),
        max_delay_seconds: Number(newPolicyMaxDelay)
      });
      setRetryPolicies(prev => [...prev, res.data]);
      setShowPolicyModal(false);
      setNewPolicyName('');
      setNewPolicyStrategy('exponential');
      setNewPolicyMaxRetries(3);
      setNewPolicyBaseDelay(5);
      setNewPolicyMaxDelay(60);
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to create retry policy');
    }
  };

  const handlePauseQueue = async (queueId: string, pause: boolean) => {
    try {
      const action = pause ? 'pause' : 'resume';
      const res = await api.post(`/queues/${queueId}/${action}`);
      setQueues(prev => prev.map(q => q.id === queueId ? res.data : q));
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to toggle queue execution state');
    }
  };

  const handleCreateJob = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentProject || !jobQueueId) return;
    
    // Build executor payload
    let payload: any = {};
    if (jobTypeName === 'http_request') {
      let bodyObj = {};
      try {
        bodyObj = JSON.parse(httpBody);
      } catch {
        alert('Invalid JSON body in HTTP payload config.');
        return;
      }
      payload = {
        url: httpUrl,
        method: httpMethod,
        body: bodyObj
      };
    } else if (jobTypeName === 'computation') {
      payload = {
        iterations: Number(compIter),
        sleep_ms: Number(compSleep)
      };
    } else if (jobTypeName === 'email_simulation') {
      payload = {
        to_email: emailTo,
        subject: emailSubject,
        failure_rate: Number(emailFailRate),
        should_fail: Number(emailFailRate) > 0.0 ? false : false
      };
    } else if (jobTypeName === 'db_query') {
      payload = {
        sql: "SELECT COUNT(*) FROM events WHERE type = 'api_call';"
      };
    }

    const jobCreate: any = {
      queue_id: jobQueueId,
      name: jobTypeName,
      payload: payload,
      priority: Number(jobPriority)
    };

    if (jobDelaySec > 0) {
      const runAt = new Date(Date.now() + jobDelaySec * 1000);
      jobCreate.run_at = runAt.toISOString();
    }

    if (jobParentId) {
      jobCreate.parent_job_id = jobParentId;
    }

    try {
      await api.post(`/projects/${currentProject.id}/jobs`, jobCreate);
      setShowJobModal(false);
      setJobPriority(0);
      setJobDelaySec(0);
      setJobParentId('');
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to submit job');
    }
  };

  const handleCancelJob = async (jobId: string) => {
    if (!confirm('Are you sure you want to cancel this queued job?')) return;
    try {
      await api.post(`/jobs/${jobId}/cancel`);
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to cancel job');
    }
  };

  const handleRetryDLQ = async (dlqId: string) => {
    try {
      await api.post(`/dlq/${dlqId}/retry`);
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to retry DLQ job');
    }
  };

  const handleDeleteDLQ = async (dlqId: string) => {
    if (!confirm('Are you sure you want to permanently delete this DLQ entry?')) return;
    try {
      await api.delete(`/dlq/${dlqId}`);
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to delete DLQ entry');
    }
  };

  // Fetch individual job details
  const fetchJobDetails = async (jobId: string) => {
    try {
      const res = await api.get(`/jobs/${jobId}`);
      setSelectedJobDetails(res.data);
      setDrawerLogs(res.data.logs || []);
    } catch (err) {
      console.error(err);
    }
  };

  const handleOpenJobDrawer = (job: Job) => {
    setSelectedJobDetails(job);
    setDrawerLogs([]);
    setShowJobDrawer(true);
    fetchJobDetails(job.id);
  };

  const logout = () => {
    setToken(null);
  };

  // Status badge styling helper
  const getStatusBadge = (status: string) => {
    const classes: any = {
      queued: 'bg-blue-900/40 text-blue-300 border-blue-800',
      scheduled: 'bg-purple-900/40 text-purple-300 border-purple-800',
      claimed: 'bg-yellow-900/40 text-yellow-300 border-yellow-800',
      running: 'bg-emerald-900/40 text-emerald-300 border-emerald-800 animate-pulse',
      completed: 'bg-green-900/40 text-green-300 border-green-800',
      failed: 'bg-red-900/40 text-red-300 border-red-800',
      dlq: 'bg-rose-950/60 text-rose-300 border-rose-900'
    };
    return (
      <span className={`px-2.5 py-1 text-xs font-semibold rounded-full border ${classes[status] || 'bg-slate-800 text-slate-400 border-slate-700'}`}>
        {status.toUpperCase()}
      </span>
    );
  };

  // Authentication view
  if (!token) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-slate-950 relative overflow-hidden">
        {/* Decorative glow gradients */}
        <div className="absolute top-1/4 left-1/4 w-96 h-96 bg-blue-600/10 rounded-full blur-3xl"></div>
        <div className="absolute bottom-1/4 right-1/4 w-96 h-96 bg-purple-600/10 rounded-full blur-3xl"></div>
        
        <div className="w-full max-w-md p-8 glass-panel rounded-2xl shadow-2xl relative z-10">
          <div className="flex flex-col items-center mb-8">
            <div className="w-12 h-12 bg-blue-600 rounded-xl flex items-center justify-center shadow-lg shadow-blue-500/30 mb-3">
              <Activity className="w-7 h-7 text-white" />
            </div>
            <h1 className="text-2xl font-extrabold text-white tracking-tight">Antigravity Scheduler</h1>
            <p className="text-slate-400 text-sm mt-1">Distributed Background Queue Engine</p>
          </div>
          
          <h2 className="text-xl font-bold text-slate-100 mb-6 text-center">
            {isRegistering ? 'Create your Account' : 'Log in to Console'}
          </h2>
          
          {authError && (
            <div className="mb-4 p-3 bg-red-950/40 border border-red-900 text-red-300 text-sm rounded-lg flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{authError}</span>
            </div>
          )}

          <form onSubmit={isRegistering ? handleRegister : handleLogin} className="space-y-4">
            {isRegistering && (
              <div>
                <label className="block text-slate-300 text-xs font-semibold uppercase mb-1.5">Full Name</label>
                <input
                  type="text"
                  required
                  placeholder="John Doe"
                  value={fullName}
                  onChange={e => setFullName(e.target.value)}
                  className="w-full px-4 py-2.5 bg-slate-900 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-blue-500 placeholder-slate-600 text-sm"
                />
              </div>
            )}
            <div>
              <label className="block text-slate-300 text-xs font-semibold uppercase mb-1.5">Email Address</label>
              <input
                type="email"
                required
                placeholder="developer@company.com"
                value={email}
                onChange={e => setEmail(e.target.value)}
                className="w-full px-4 py-2.5 bg-slate-900 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-blue-500 placeholder-slate-600 text-sm"
              />
            </div>
            <div>
              <label className="block text-slate-300 text-xs font-semibold uppercase mb-1.5">Password</label>
              <input
                type="password"
                required
                placeholder="••••••••"
                value={password}
                onChange={e => setPassword(e.target.value)}
                className="w-full px-4 py-2.5 bg-slate-900 border border-slate-800 rounded-lg text-slate-100 focus:outline-none focus:border-blue-500 placeholder-slate-600 text-sm"
              />
            </div>
            
            <button
              type="submit"
              disabled={authLoading}
              className="w-full py-3 bg-blue-600 hover:bg-blue-500 active:bg-blue-700 disabled:bg-blue-800 text-white font-bold rounded-lg transition-colors flex items-center justify-center gap-2 mt-6 text-sm"
            >
              {authLoading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                isRegistering ? 'Sign Up' : 'Sign In'
              )}
            </button>
          </form>
          
          <div className="mt-6 text-center">
            <button
              onClick={() => {
                setIsRegistering(!isRegistering);
                setAuthError('');
              }}
              className="text-blue-400 hover:text-blue-300 text-xs font-medium"
            >
              {isRegistering ? 'Already have an account? Sign In' : "Don't have an account? Sign Up"}
            </button>
          </div>
        </div>
      </div>
    );
  }

  // Dashboard / App content view
  return (
    <div className="min-h-screen bg-slate-950 flex text-slate-100">
      
      {/* Sidebar Nav */}
      <aside className="w-64 bg-slate-900/50 border-r border-slate-800 flex flex-col z-20">
        
        {/* Brand */}
        <div className="p-6 border-b border-slate-800 flex items-center gap-3">
          <div className="w-8 h-8 bg-blue-600 rounded-lg flex items-center justify-center shadow-lg shadow-blue-500/20">
            <Activity className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="font-extrabold text-sm text-white leading-none">Scheduler</h1>
            <span className="text-[10px] text-slate-500 tracking-wider font-semibold uppercase">Console v1.0</span>
          </div>
        </div>

        {/* User Context Info */}
        <div className="px-6 py-4 border-b border-slate-800 bg-slate-950/30">
          <div className="flex items-center gap-2 text-xs text-slate-400">
            <Shield className="w-3.5 h-3.5 text-blue-500" />
            <span className="font-semibold text-slate-300 truncate max-w-[130px]" title={user?.full_name}>
              {user?.full_name}
            </span>
            <span className="px-1.5 py-0.5 bg-slate-800 text-[10px] text-slate-400 rounded capitalize">
              {user?.role}
            </span>
          </div>
        </div>

        {/* Organization / Project Selectors */}
        <div className="p-4 border-b border-slate-800 space-y-3">
          <div>
            <div className="flex items-center justify-between mb-1">
              <span className="text-[10px] text-slate-500 uppercase font-bold tracking-wider flex items-center gap-1">
                <Users className="w-3 h-3" /> Organization
              </span>
              <button 
                onClick={() => setShowOrgModal(true)} 
                className="text-[10px] text-blue-400 hover:text-blue-300 flex items-center gap-0.5"
              >
                <Plus className="w-2.5 h-2.5" /> New
              </button>
            </div>
            <select
              value={currentOrg?.id || ''}
              onChange={e => {
                const org = organizations.find(o => o.id === e.target.value);
                if (org) setCurrentOrg(org);
              }}
              className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs focus:outline-none focus:border-blue-500 text-slate-300"
            >
              {organizations.map(o => (
                <option key={o.id} value={o.id}>{o.name}</option>
              ))}
            </select>
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <span className="text-[10px] text-slate-500 uppercase font-bold tracking-wider flex items-center gap-1">
                <Briefcase className="w-3 h-3" /> Project
              </span>
              <button 
                onClick={() => setShowProjectModal(true)} 
                className="text-[10px] text-blue-400 hover:text-blue-300 flex items-center gap-0.5"
              >
                <Plus className="w-2.5 h-2.5" /> New
              </button>
            </div>
            <select
              value={currentProject?.id || ''}
              onChange={e => {
                const proj = projects.find(p => p.id === e.target.value);
                if (proj) setCurrentProject(proj);
              }}
              className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs focus:outline-none focus:border-blue-500 text-slate-300"
            >
              {projects.map(p => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Tab Navigation */}
        <nav className="flex-1 p-4 space-y-1">
          <button
            onClick={() => setActiveTab('dashboard')}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-semibold transition-colors ${activeTab === 'dashboard' ? 'bg-blue-600/10 text-blue-400 border border-blue-900/30' : 'text-slate-400 hover:bg-slate-900/40 hover:text-slate-200'}`}
          >
            <Server className="w-4 h-4" />
            <span>Worker Telemetry</span>
          </button>

          <button
            onClick={() => setActiveTab('projects')}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-semibold transition-colors ${activeTab === 'projects' ? 'bg-blue-600/10 text-blue-400 border border-blue-900/30' : 'text-slate-400 hover:bg-slate-900/40 hover:text-slate-200'}`}
          >
            <Settings className="w-4 h-4" />
            <span>Queues & Policies</span>
          </button>

          <button
            onClick={() => setActiveTab('jobs')}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-semibold transition-colors ${activeTab === 'jobs' ? 'bg-blue-600/10 text-blue-400 border border-blue-900/30' : 'text-slate-400 hover:bg-slate-900/40 hover:text-slate-200'}`}
          >
            <Terminal className="w-4 h-4" />
            <span>Jobs Explorer</span>
          </button>

          <button
            onClick={() => setActiveTab('dlq')}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-semibold transition-colors ${activeTab === 'dlq' ? 'bg-blue-600/10 text-blue-400 border border-blue-900/30' : 'text-slate-400 hover:bg-slate-900/40 hover:text-slate-200'}`}
          >
            <AlertTriangle className="w-4 h-4" />
            <div className="flex items-center justify-between w-full">
              <span>Dead Letter Queue</span>
              {dlqEntries.length > 0 && (
                <span className="px-1.5 py-0.5 text-[9px] font-bold bg-rose-950/60 border border-rose-900 text-rose-400 rounded-full">
                  {dlqEntries.length}
                </span>
              )}
            </div>
          </button>

          <button
            onClick={() => setActiveTab('batches')}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-semibold transition-colors ${activeTab === 'batches' ? 'bg-blue-600/10 text-blue-400 border border-blue-900/30' : 'text-slate-400 hover:bg-slate-900/40 hover:text-slate-200'}`}
          >
            <Briefcase className="w-4 h-4" />
            <span>Batch Orchestration</span>
          </button>

          <button
            onClick={() => setActiveTab('metrics')}
            className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-xs font-semibold transition-colors ${activeTab === 'metrics' ? 'bg-blue-600/10 text-blue-400 border border-blue-900/30' : 'text-slate-400 hover:bg-slate-900/40 hover:text-slate-200'}`}
          >
            <BarChart3 className="w-4 h-4" />
            <span>Analytics & Charts</span>
          </button>
        </nav>

        {/* Footer actions */}
        <div className="p-4 border-t border-slate-800">
          <button
            onClick={logout}
            className="w-full flex items-center gap-3 px-3 py-2 text-xs font-semibold text-slate-400 hover:bg-slate-900/60 hover:text-slate-200 rounded-lg transition-colors"
          >
            <LogOut className="w-4 h-4 text-slate-500" />
            <span>Log Out</span>
          </button>
        </div>
      </aside>

      {/* Main Panel Content Area */}
      <main className="flex-1 flex flex-col min-h-screen relative overflow-y-auto">
        
        {/* Top Header navbar */}
        <header className="h-16 border-b border-slate-800/80 bg-slate-900/20 backdrop-blur px-8 flex items-center justify-between z-10 sticky top-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-medium text-slate-500">Project Console</span>
            <ChevronRight className="w-3.5 h-3.5 text-slate-600" />
            <span className="text-sm font-bold text-white uppercase tracking-wider">{currentProject?.name || 'No Project Selected'}</span>
          </div>

          <div className="flex items-center gap-4">
            {/* WS Live Update indicator */}
            <div className="flex items-center gap-2 px-3 py-1.5 bg-slate-900 border border-slate-800 rounded-lg">
              <span className={`w-2 h-2 rounded-full ${wsConnected ? 'bg-emerald-500 animate-ping' : 'bg-red-500'}`}></span>
              <span className={`w-2 h-2 rounded-full -ml-4 ${wsConnected ? 'bg-emerald-500' : 'bg-red-500'}`}></span>
              <span className="text-[10px] text-slate-400 font-bold uppercase tracking-wider">
                {wsConnected ? 'WebSocket Live' : 'HTTP Polling'}
              </span>
            </div>

            <button
              onClick={fetchProjectData}
              disabled={loading}
              className="p-2 bg-slate-900 hover:bg-slate-800 border border-slate-800 rounded-lg transition-colors flex items-center justify-center text-slate-300"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </header>

        {/* Content Box */}
        <div className="flex-1 p-8 space-y-6">
          {loading && !metrics ? (
            <div className="flex flex-col items-center justify-center h-96">
              <Loader2 className="w-8 h-8 animate-spin text-blue-500 mb-2" />
              <p className="text-slate-400 text-sm">Synchronizing dashboard telemetry...</p>
            </div>
          ) : (
            <>
              {/* Stat grid widgets */}
              {metrics && (
                <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-4">
                  <div className="glass-card hover-scale p-5 rounded-xl border border-slate-800">
                    <span className="text-[10px] uppercase text-slate-500 font-extrabold tracking-wider block">Queue Depth</span>
                    <span className="text-2xl font-black text-blue-400 mt-1 block">{metrics.queue_depth}</span>
                  </div>

                  <div className="glass-card hover-scale p-5 rounded-xl border border-slate-800">
                    <span className="text-[10px] uppercase text-slate-500 font-extrabold tracking-wider block">Running Tasks</span>
                    <span className="text-2xl font-black text-amber-400 mt-1 block">
                      {metrics.status_breakdown.running + metrics.status_breakdown.claimed}
                    </span>
                  </div>

                  <div className="glass-card hover-scale p-5 rounded-xl border border-slate-800">
                    <span className="text-[10px] uppercase text-slate-500 font-extrabold tracking-wider block">Throughput</span>
                    <span className="text-2xl font-black text-emerald-400 mt-1 block">{metrics.jobs_per_minute} <span className="text-xs font-semibold text-slate-500">J/m</span></span>
                  </div>

                  <div className="glass-card hover-scale p-5 rounded-xl border border-slate-800">
                    <span className="text-[10px] uppercase text-slate-500 font-extrabold tracking-wider block">Avg Duration</span>
                    <span className="text-2xl font-black text-purple-400 mt-1 block">{metrics.avg_execution_time_ms} <span className="text-xs font-semibold text-slate-500">ms</span></span>
                  </div>

                  <div className="glass-card hover-scale p-5 rounded-xl border border-slate-800">
                    <span className="text-[10px] uppercase text-slate-500 font-extrabold tracking-wider block">Success Rate</span>
                    <span className="text-2xl font-black text-green-400 mt-1 block">{metrics.success_rate}%</span>
                  </div>

                  <div className="glass-card hover-scale p-5 rounded-xl border border-slate-800 text-rose-400">
                    <span className="text-[10px] uppercase text-slate-500 font-extrabold tracking-wider block">Retry Rate</span>
                    <span className="text-2xl font-black mt-1 block">{metrics.retry_rate}</span>
                  </div>
                </div>
              )}

              {/* View Tab Switching */}
              {activeTab === 'dashboard' && renderDashboardTab()}
              {activeTab === 'projects' && renderProjectsTab()}
              {activeTab === 'jobs' && renderJobsTab()}
              {activeTab === 'batches' && renderBatchesTab()}
              {activeTab === 'dlq' && renderDLQTab()}
              {activeTab === 'metrics' && renderMetricsTab()}
            </>
          )}
        </div>
      </main>

      {/* RENDER FORMS AND DRAWERS MODALS */}
      {showOrgModal && renderOrgModal()}
      {showProjectModal && renderProjectModal()}
      {showQueueModal && renderQueueModal()}
      {showPolicyModal && renderPolicyModal()}
      {showJobModal && renderJobModal()}
      {showJobDrawer && renderJobDrawer()}
      {showBatchModal && renderBatchModal()}
    </div>
  );

  // VIEW TAB: DASHBOARD (Worker Status, Queue Priority List)
  function renderDashboardTab() {
    return (
      <div className="space-y-6">
        
        {/* Worker Telemetry Grid */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h3 className="text-base font-extrabold text-white flex items-center gap-2">
                <Cpu className="w-5 h-5 text-blue-500" /> Active Worker Nodes
              </h3>
              <p className="text-slate-400 text-xs mt-1">Live updates showing CPU, memory loads, and concurrent executing tasks.</p>
            </div>
            <span className="px-2.5 py-1 bg-blue-950/40 text-blue-400 border border-blue-900 text-xs font-bold rounded-lg">
              {metrics?.workers?.length || 0} Registered
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
                  <th className="pb-3">Worker ID</th>
                  <th className="pb-3">Status</th>
                  <th className="pb-3">Vitals (CPU / RAM)</th>
                  <th className="pb-3 text-center">Concurrency utilization</th>
                  <th className="pb-3">Last Heartbeat</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/40">
                {metrics?.workers?.map((w: any) => (
                  <tr key={w.id} className="hover:bg-slate-900/10">
                    <td className="py-4 font-bold text-slate-200">{w.name} <span className="text-[10px] font-normal text-slate-500 block">{w.id}</span></td>
                    <td className="py-4">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${w.status === 'active' ? 'bg-green-950/60 border border-green-900 text-green-400' : 'bg-slate-800 border border-slate-700 text-slate-400'}`}>
                        {w.status.toUpperCase()}
                      </span>
                    </td>
                    <td className="py-4 space-y-1.5">
                      <div className="flex items-center gap-4">
                        <div className="flex items-center gap-1 text-[10px] text-slate-400">
                          <span className="font-semibold text-slate-300">CPU</span> {w.cpu_usage}%
                        </div>
                        <div className="w-20 bg-slate-850 rounded-full h-1.5">
                          <div className="bg-blue-500 h-1.5 rounded-full" style={{ width: `${w.cpu_usage}%` }}></div>
                        </div>
                      </div>
                      <div className="flex items-center gap-4">
                        <div className="flex items-center gap-1 text-[10px] text-slate-400">
                          <span className="font-semibold text-slate-300">RAM</span> {w.memory_usage}%
                        </div>
                        <div className="w-20 bg-slate-850 rounded-full h-1.5">
                          <div className="bg-purple-500 h-1.5 rounded-full" style={{ width: `${w.memory_usage}%` }}></div>
                        </div>
                      </div>
                    </td>
                    <td className="py-4 text-center">
                      <div className="inline-block px-3 py-1 bg-slate-900 border border-slate-850 rounded-lg">
                        <span className="font-black text-slate-200">{w.active_jobs_count}</span>
                        <span className="text-slate-500 mx-1">/</span>
                        <span className="text-slate-400">{w.concurrency_limit}</span>
                      </div>
                      <div className="w-32 bg-slate-850 h-1 rounded-full mx-auto mt-2 overflow-hidden">
                        <div className="bg-blue-600 h-1" style={{ width: `${(w.active_jobs_count / w.concurrency_limit) * 100}%` }}></div>
                      </div>
                    </td>
                    <td className="py-4 text-slate-400 font-mono">
                      {new Date(w.last_heartbeat).toLocaleTimeString()}
                    </td>
                  </tr>
                ))}
                {(!metrics?.workers || metrics.workers.length === 0) && (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-slate-500 font-medium">
                      No worker heartbeats registered. Please check that the worker container is running.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Queues State */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h3 className="text-base font-extrabold text-white flex items-center gap-2">
                <Database className="w-5 h-5 text-purple-500" /> Active Queues
              </h3>
              <p className="text-slate-400 text-xs mt-1">Status of message queues, including paused triggers and priorities.</p>
            </div>
            <button
              onClick={() => setShowQueueModal(true)}
              className="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg flex items-center gap-1 transition-colors"
            >
              <Plus className="w-4 h-4" /> Add Queue
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {queues.map(q => {
              const metric = metrics?.queue_metrics?.find((qm: any) => qm.id === q.id);
              
              return (
                <div key={q.id} className="bg-slate-900/40 border border-slate-800 rounded-xl p-5 space-y-4 hover:border-slate-700/60 transition-colors">
                  <div className="flex items-center justify-between">
                    <div>
                      <h4 className="font-extrabold text-slate-100 flex items-center gap-2 text-sm">
                        {q.name}
                        <span className="px-1.5 py-0.5 bg-slate-850 text-slate-400 text-[9px] font-bold rounded">
                          P: {q.priority}
                        </span>
                      </h4>
                      <span className="text-[10px] text-slate-500 block font-mono truncate max-w-[150px]">{q.id}</span>
                    </div>

                    <div className="flex items-center gap-2">
                      {q.is_paused ? (
                        <span className="px-2 py-0.5 bg-red-950/60 border border-red-900 text-red-400 text-[10px] font-bold rounded">PAUSED</span>
                      ) : (
                        <span className="px-2 py-0.5 bg-green-950/60 border border-green-900 text-green-400 text-[10px] font-bold rounded">ACTIVE</span>
                      )}
                      
                      <button
                        onClick={() => handlePauseQueue(q.id, !q.is_paused)}
                        className={`p-1.5 border rounded-lg transition-colors flex items-center justify-center ${q.is_paused ? 'bg-green-950/20 border-green-900 text-green-400 hover:bg-green-950/40' : 'bg-red-950/20 border-red-900 text-red-400 hover:bg-red-950/40'}`}
                        title={q.is_paused ? 'Resume polling' : 'Pause polling'}
                      >
                        {q.is_paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>

                  {/* Queue counters */}
                  <div className="grid grid-cols-3 gap-2 text-center text-xs">
                    <div className="p-2 bg-slate-950/40 rounded-lg border border-slate-850">
                      <span className="text-slate-500 text-[10px] uppercase block font-semibold">Depth</span>
                      <span className="text-sm font-black text-blue-400 mt-0.5 block">{metric?.depth || 0}</span>
                    </div>
                    <div className="p-2 bg-slate-950/40 rounded-lg border border-slate-850">
                      <span className="text-slate-500 text-[10px] uppercase block font-semibold">Running</span>
                      <span className="text-sm font-black text-amber-400 mt-0.5 block">{metric?.running || 0}</span>
                    </div>
                    <div className="p-2 bg-slate-950/40 rounded-lg border border-slate-850">
                      <span className="text-slate-500 text-[10px] uppercase block font-semibold">Failed</span>
                      <span className="text-sm font-black text-red-400 mt-0.5 block">{metric?.failed || 0}</span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-[10px] text-slate-400 border-t border-slate-800/60 pt-3">
                    <span>Concurrency Limit: <strong className="text-slate-200">{q.concurrency_limit}</strong></span>
                    <span className="text-blue-400 font-semibold truncate max-w-[100px]" title={retryPolicies.find(p => p.id === q.retry_policy_id)?.name}>
                      {retryPolicies.find(p => p.id === q.retry_policy_id)?.name || 'No Policy'}
                    </span>
                  </div>
                </div>
              );
            })}
            {queues.length === 0 && (
              <div className="col-span-full py-8 text-center text-slate-500">
                No queues created in this project. Click 'Add Queue' to configure one.
              </div>
            )}
          </div>
        </div>

      </div>
    );
  }

  // VIEW TAB: QUEUES & POLICIES Configuration
  function renderProjectsTab() {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* Queues list detail */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800 space-y-6">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-extrabold text-white">Queue Architecture</h3>
            <button
              onClick={() => setShowQueueModal(true)}
              className="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg flex items-center gap-1 transition-colors"
            >
              <Plus className="w-4 h-4" /> Add Queue
            </button>
          </div>

          <div className="space-y-3">
            {queues.map(q => (
              <div key={q.id} className="p-4 bg-slate-900 border border-slate-850 rounded-xl flex items-center justify-between hover:border-slate-800 transition-colors">
                <div>
                  <h4 className="font-extrabold text-slate-200 text-sm flex items-center gap-2">
                    {q.name}
                    <span className="px-1.5 py-0.5 bg-slate-800 text-slate-400 text-[9px] rounded font-mono">
                      Priority: {q.priority}
                    </span>
                  </h4>
                  <p className="text-slate-400 text-[10px] mt-1">
                    Concurrency: {q.concurrency_limit} workers limit • Policy:{' '}
                    <span className="text-blue-400 font-semibold">
                      {retryPolicies.find(p => p.id === q.retry_policy_id)?.name || 'Default Fix Retry'}
                    </span>
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handlePauseQueue(q.id, !q.is_paused)}
                    className={`px-2.5 py-1.5 text-[10px] font-bold border rounded-lg transition-colors flex items-center gap-1 ${q.is_paused ? 'bg-green-950/20 border-green-900 text-green-400' : 'bg-red-950/20 border-red-900 text-red-400'}`}
                  >
                    {q.is_paused ? (
                      <><Play className="w-3 h-3" /> Resume</>
                    ) : (
                      <><Pause className="w-3 h-3" /> Pause</>
                    )}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Retry policies settings */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800 space-y-6">
          <div className="flex items-center justify-between">
            <h3 className="text-base font-extrabold text-white">Retry Backoff Policies</h3>
            <button
              onClick={() => setShowPolicyModal(true)}
              className="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg flex items-center gap-1 transition-colors"
            >
              <Plus className="w-4 h-4" /> Add Policy
            </button>
          </div>

          <div className="space-y-3">
            {retryPolicies.map(p => (
              <div key={p.id} className="p-4 bg-slate-900 border border-slate-850 rounded-xl space-y-2">
                <div className="flex items-center justify-between">
                  <h4 className="font-extrabold text-slate-200 text-sm flex items-center gap-2">
                    {p.name}
                    <span className="px-1.5 py-0.5 bg-blue-950/60 border border-blue-900 text-blue-400 text-[9px] rounded font-bold uppercase">
                      {p.strategy}
                    </span>
                  </h4>
                  <span className="text-[10px] text-slate-500 font-mono">{p.id}</span>
                </div>

                <div className="grid grid-cols-3 gap-2 text-center text-[10px] text-slate-400 border-t border-slate-800/40 pt-2.5">
                  <div>
                    <span className="block text-slate-500">Max Retries</span>
                    <strong className="text-slate-200 mt-0.5 block">{p.max_retries} attempts</strong>
                  </div>
                  <div>
                    <span className="block text-slate-500">Base Delay</span>
                    <strong className="text-slate-200 mt-0.5 block">{p.base_delay_seconds}s</strong>
                  </div>
                  <div>
                    <span className="block text-slate-500">Max Delay</span>
                    <strong className="text-slate-200 mt-0.5 block">{p.max_delay_seconds}s</strong>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

      </div>
    );
  }

  // VIEW TAB: JOBS EXPLORER (Job list, enqueuer, drawer details)
  function renderJobsTab() {
    return (
      <div className="space-y-6">
        
        {/* Controls, Filters and Enqueuer Trigger */}
        <div className="flex flex-col md:flex-row items-center justify-between gap-4 bg-slate-900/30 p-4 rounded-xl border border-slate-850">
          
          <div className="flex flex-wrap items-center gap-3 w-full md:w-auto">
            {/* Search */}
            <div className="relative">
              <input
                type="text"
                placeholder="Search jobs..."
                value={jobSearchQuery}
                onChange={e => setJobSearchQuery(e.target.value)}
                className="w-48 pl-8 pr-4 py-1.5 bg-slate-900 border border-slate-850 rounded-lg text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-blue-500"
              />
              <Search className="w-3.5 h-3.5 text-slate-500 absolute left-2.5 top-2.5" />
            </div>

            {/* Status Selector */}
            <div className="flex items-center gap-1.5 text-xs">
              <span className="text-slate-400 text-xs font-bold uppercase tracking-wider flex items-center gap-1">
                <ListFilter className="w-3.5 h-3.5 text-slate-500" /> Filter
              </span>
              <select
                value={jobStatusFilter}
                onChange={e => setJobStatusFilter(e.target.value)}
                className="bg-slate-900 border border-slate-850 rounded px-2.5 py-1.5 text-xs text-slate-300 focus:outline-none"
              >
                <option value="all">All States</option>
                <option value="queued">Queued</option>
                <option value="scheduled">Scheduled</option>
                <option value="running">Running</option>
                <option value="completed">Completed</option>
                <option value="failed">Failed</option>
                <option value="dlq">DLQ</option>
              </select>
            </div>
          </div>

          <button
            onClick={() => {
              if (queues.length === 0) {
                alert('Please create at least one queue before enqueuing a job.');
                return;
              }
              setShowJobModal(true);
            }}
            className="w-full md:w-auto px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg flex items-center justify-center gap-1.5 transition-colors"
          >
            <Plus className="w-4 h-4" /> Trigger New Job
          </button>
        </div>

        {/* Jobs List Grid */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-800 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
                  <th className="pb-3">Job Name</th>
                  <th className="pb-3">Status</th>
                  <th className="pb-3">Queue</th>
                  <th className="pb-3">Priority offset</th>
                  <th className="pb-3">Retries</th>
                  <th className="pb-3">Run Timestamp</th>
                  <th className="pb-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/40">
                {jobs.map(j => {
                  const targetQueue = queues.find(q => q.id === j.queue_id);
                  
                  return (
                    <tr 
                      key={j.id} 
                      className="hover:bg-slate-900/10 cursor-pointer group"
                      onClick={() => handleOpenJobDrawer(j)}
                    >
                      <td className="py-4">
                        <div className="font-bold text-slate-200 group-hover:text-blue-400 transition-colors flex items-center gap-2">
                          {j.name}
                          {j.parent_job_id && (
                            <span className="px-1.5 py-0.5 bg-slate-800 text-slate-400 rounded text-[9px] font-mono">
                              Dep
                            </span>
                          )}
                        </div>
                        <span className="text-[10px] text-slate-500 font-mono block">{j.id}</span>
                      </td>
                      <td className="py-4">
                        {getStatusBadge(j.status)}
                      </td>
                      <td className="py-4 text-slate-300 font-medium">
                        {targetQueue?.name || 'Unknown Queue'}
                      </td>
                      <td className="py-4 text-center text-slate-300">
                        {j.priority > 0 ? `+${j.priority}` : j.priority}
                      </td>
                      <td className="py-4 text-slate-400 font-semibold">
                        {j.retry_count} / {j.max_retries}
                      </td>
                      <td className="py-4 text-slate-400 font-mono">
                        {new Date(j.run_at).toLocaleString()}
                      </td>
                      <td className="py-4 text-right" onClick={e => e.stopPropagation()}>
                        {(j.status === 'queued' || j.status === 'scheduled') && (
                          <button
                            onClick={() => handleCancelJob(j.id)}
                            className="p-1.5 bg-red-950/20 border border-red-900 text-red-400 hover:bg-red-950/40 rounded-lg transition-colors"
                            title="Cancel job"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
                {jobs.length === 0 && (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-slate-500 font-medium">
                      No jobs matched the current filters.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

      </div>
    );
  }

  // VIEW TAB: DEAD LETTER QUEUE (Purging, retries)
  function renderDLQTab() {
    return (
      <div className="glass-panel p-6 rounded-xl border border-slate-800 space-y-6">
        <div>
          <h3 className="text-base font-extrabold text-white flex items-center gap-2">
            <AlertTriangle className="w-5 h-5 text-rose-500" /> Dead Letter Queue (DLQ) Management
          </h3>
          <p className="text-slate-400 text-xs mt-1">Jobs that exceeded all configured execution retries end up here. Inspect issues and retry or purge them.</p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs border-collapse">
            <thead>
              <tr className="border-b border-slate-800 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
                <th className="pb-3">Failed Job ID</th>
                <th className="pb-3">Failed At</th>
                <th className="pb-3">Error Cause</th>
                <th className="pb-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/40">
              {dlqEntries.map(d => (
                <tr key={d.id} className="hover:bg-slate-900/10">
                  <td className="py-4">
                    <span className="font-bold text-slate-200 block">Job ID: {d.job_id}</span>
                    <span className="text-[10px] text-slate-500 font-mono block">DLQ Record: {d.id}</span>
                  </td>
                  <td className="py-4 text-slate-400 font-mono">
                    {new Date(d.failed_at).toLocaleString()}
                  </td>
                  <td className="py-4 max-w-sm">
                    <p className="text-red-400 font-semibold truncate" title={d.error_message}>{d.error_message}</p>
                    {d.stack_trace && (
                      <span className="text-[10px] text-slate-500 font-mono block truncate max-w-xs">{d.stack_trace}</span>
                    )}
                  </td>
                  <td className="py-4 text-right space-x-2">
                    <button
                      onClick={() => handleRetryDLQ(d.id)}
                      className="px-2.5 py-1.5 bg-green-950/20 border border-green-900 text-green-400 hover:bg-green-950/40 rounded-lg text-[10px] font-bold transition-colors inline-flex items-center gap-1"
                    >
                      <RefreshCw className="w-3 h-3" /> Re-Enqueue
                    </button>
                    <button
                      onClick={() => handleDeleteDLQ(d.id)}
                      className="p-1.5 bg-red-950/20 border border-red-900 text-red-400 hover:bg-red-950/40 rounded-lg transition-colors inline-flex"
                      title="Purge trace"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
              {dlqEntries.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-8 text-center text-slate-500 font-medium">
                    Dead Letter Queue is empty! No failed jobs detected.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  // VIEW TAB: METRICS (Recharts dashboard)
  function renderMetricsTab() {
    if (!metrics) return null;

    // Build data for status breakdown pie chart
    const pieData = Object.entries(metrics.status_breakdown)
      .map(([name, value]) => ({ name: name.toUpperCase(), value: value as number }))
      .filter(item => item.value > 0);

    const COLORS = {
      QUEUED: '#3b82f6',
      SCHEDULED: '#8b5cf6',
      CLAIMED: '#f59e0b',
      RUNNING: '#10b981',
      COMPLETED: '#22c55e',
      FAILED: '#ef4444',
      DLQ: '#f43f5e'
    };

    // Simulated throughput timeline data for demonstration
    const throughputTimeline = [
      { name: '10m ago', throughput: metrics.jobs_per_minute },
      { name: '8m ago', throughput: Math.max(0, metrics.jobs_per_minute - 0.2) },
      { name: '6m ago', throughput: metrics.jobs_per_minute + 0.4 },
      { name: '4m ago', throughput: metrics.jobs_per_minute + 0.1 },
      { name: '2m ago', throughput: metrics.jobs_per_minute + 0.5 },
      { name: 'Now', throughput: metrics.jobs_per_minute },
    ];

    // Build bar chart data for queue depths
    const barData = metrics.queue_metrics.map((qm: any) => ({
      name: qm.name,
      depth: qm.depth,
      running: qm.running,
      failed: qm.failed
    }));

    return (
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        
        {/* Job State Distribution Pie Chart */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800 flex flex-col">
          <h3 className="text-base font-extrabold text-white mb-6">Job Distribution Breakdown</h3>
          <div className="h-64 flex items-center justify-center">
            {pieData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={80}
                    paddingAngle={5}
                    dataKey="value"
                  >
                    {pieData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={(COLORS as any)[entry.name] || '#64748b'} />
                    ))}
                  </Pie>
                  <Tooltip 
                    contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', borderRadius: '8px' }}
                    itemStyle={{ color: '#f1f5f9' }}
                  />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="text-slate-500 text-xs">No active jobs to visualize. Submit jobs to see charts.</div>
            )}
          </div>
        </div>

        {/* Throughput Timeline Area Chart */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800 flex flex-col">
          <h3 className="text-base font-extrabold text-white mb-6">Execution Throughput (Jobs/Min)</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={throughputTimeline}>
                <defs>
                  <linearGradient id="colorThroughput" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3}/>
                    <stop offset="95%" stopColor="#3b82f6" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={10} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', borderRadius: '8px' }}
                  itemStyle={{ color: '#f1f5f9' }}
                />
                <Area type="monotone" dataKey="throughput" stroke="#3b82f6" fillOpacity={1} fill="url(#colorThroughput)" name="Jobs / Min" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Queue depths Bar Chart */}
        <div className="glass-panel p-6 rounded-xl border border-slate-800 lg:col-span-2 flex flex-col">
          <h3 className="text-base font-extrabold text-white mb-6">Queue Volume Comparisons</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="name" stroke="#64748b" fontSize={10} />
                <YAxis stroke="#64748b" fontSize={10} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', borderColor: '#1e293b', borderRadius: '8px' }}
                  itemStyle={{ color: '#f1f5f9' }}
                />
                <Legend />
                <Bar dataKey="depth" fill="#3b82f6" name="Queued (Depth)" />
                <Bar dataKey="running" fill="#f59e0b" name="Running" />
                <Bar dataKey="failed" fill="#ef4444" name="Failed" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

      </div>
    );
  }

  // FORM MODAL: ORGANIZATION
  function renderOrgModal() {
    return (
      <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
        <div className="w-full max-w-sm glass-panel p-6 rounded-xl border border-slate-800 relative">
          <button 
            onClick={() => setShowOrgModal(false)} 
            className="absolute top-4 right-4 text-slate-500 hover:text-slate-355"
          >
            <X className="w-4 h-4" />
          </button>
          
          <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4">Create Organization</h3>
          <form onSubmit={handleCreateOrg} className="space-y-4">
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Org Name</label>
              <input
                type="text"
                required
                value={newOrgName}
                onChange={e => setNewOrgName(e.target.value)}
                placeholder="Enterprise Engineering"
                className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500 placeholder-slate-700"
              />
            </div>
            <button
              type="submit"
              className="w-full py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded"
            >
              Save Organization
            </button>
          </form>
        </div>
      </div>
    );
  }

  // FORM MODAL: PROJECT
  function renderProjectModal() {
    return (
      <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
        <div className="w-full max-w-sm glass-panel p-6 rounded-xl border border-slate-800 relative">
          <button 
            onClick={() => setShowProjectModal(false)} 
            className="absolute top-4 right-4 text-slate-500 hover:text-slate-355"
          >
            <X className="w-4 h-4" />
          </button>
          
          <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4">Create Project</h3>
          <form onSubmit={handleCreateProject} className="space-y-4">
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Project Name</label>
              <input
                type="text"
                required
                value={newProjectName}
                onChange={e => setNewProjectName(e.target.value)}
                placeholder="Payment Processors"
                className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500 placeholder-slate-700"
              />
            </div>
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Description (Optional)</label>
              <textarea
                value={newProjectDesc}
                onChange={e => setNewProjectDesc(e.target.value)}
                placeholder="Microservice hooks and web scrapers."
                className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500 placeholder-slate-700 h-20 resize-none"
              />
            </div>
            <button
              type="submit"
              className="w-full py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded"
            >
              Create Project
            </button>
          </form>
        </div>
      </div>
    );
  }

  // FORM MODAL: QUEUE
  function renderQueueModal() {
    return (
      <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
        <div className="w-full max-w-sm glass-panel p-6 rounded-xl border border-slate-800 relative">
          <button 
            onClick={() => setShowQueueModal(false)} 
            className="absolute top-4 right-4 text-slate-500 hover:text-slate-355"
          >
            <X className="w-4 h-4" />
          </button>
          
          <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4 font-extrabold">Configure Queue</h3>
          <form onSubmit={handleCreateQueue} className="space-y-4">
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Queue Name</label>
              <input
                type="text"
                required
                value={newQueueName}
                onChange={e => setNewQueueName(e.target.value)}
                placeholder="notifications_queue"
                className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500 placeholder-slate-700"
              />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-slate-400 text-xs font-semibold mb-1">Priority</label>
                <input
                  type="number"
                  required
                  min={1}
                  value={newQueuePriority}
                  onChange={e => setNewQueuePriority(Number(e.target.value))}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-slate-400 text-xs font-semibold mb-1">Concurrency Limit</label>
                <input
                  type="number"
                  required
                  min={1}
                  value={newQueueConcurrency}
                  onChange={e => setNewQueueConcurrency(Number(e.target.value))}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                />
              </div>
            </div>
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Retry Policy (Optional)</label>
              <select
                value={newQueuePolicyId}
                onChange={e => setNewQueuePolicyId(e.target.value)}
                className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-2 text-xs text-slate-300 focus:outline-none focus:border-blue-500"
              >
                <option value="">No Retry Policy (System Defaults)</option>
                {retryPolicies.map(p => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            </div>
            
            <button
              type="submit"
              className="w-full py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded"
            >
              Save Queue
            </button>
          </form>
        </div>
      </div>
    );
  }

  // FORM MODAL: RETRY POLICY
  function renderPolicyModal() {
    return (
      <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
        <div className="w-full max-w-sm glass-panel p-6 rounded-xl border border-slate-800 relative">
          <button 
            onClick={() => setShowPolicyModal(false)} 
            className="absolute top-4 right-4 text-slate-500 hover:text-slate-355"
          >
            <X className="w-4 h-4" />
          </button>
          
          <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4 font-extrabold">Define Retry Policy</h3>
          <form onSubmit={handleCreatePolicy} className="space-y-4">
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Policy Name</label>
              <input
                type="text"
                required
                value={newPolicyName}
                onChange={e => setNewPolicyName(e.target.value)}
                placeholder="Linear Backoff 5 Att"
                className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500 placeholder-slate-700"
              />
            </div>
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Strategy Type</label>
              <select
                value={newPolicyStrategy}
                onChange={e => setNewPolicyStrategy(e.target.value)}
                className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-2 text-xs text-slate-300 focus:outline-none focus:border-blue-500"
              >
                <option value="fixed">Fixed Delay</option>
                <option value="linear">Linear Backoff</option>
                <option value="exponential">Exponential Backoff</option>
              </select>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <label className="block text-slate-400 text-[10px] font-semibold mb-1">Max Retries</label>
                <input
                  type="number"
                  required
                  min={0}
                  value={newPolicyMaxRetries}
                  onChange={e => setNewPolicyMaxRetries(Number(e.target.value))}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-2 py-1.5 text-xs text-white focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-slate-400 text-[10px] font-semibold mb-1">Base Delay (s)</label>
                <input
                  type="number"
                  required
                  min={1}
                  value={newPolicyBaseDelay}
                  onChange={e => setNewPolicyBaseDelay(Number(e.target.value))}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-2 py-1.5 text-xs text-white focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-slate-400 text-[10px] font-semibold mb-1">Max Delay (s)</label>
                <input
                  type="number"
                  required
                  min={1}
                  value={newPolicyMaxDelay}
                  onChange={e => setNewPolicyMaxDelay(Number(e.target.value))}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-2 py-1.5 text-xs text-white focus:outline-none"
                />
              </div>
            </div>
            <button
              type="submit"
              className="w-full py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded"
            >
              Create Retry Policy
            </button>
          </form>
        </div>
      </div>
    );
  }

  // FORM MODAL: JOB TRIGGER
  function renderJobModal() {
    return (
      <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
        <div className="w-full max-w-lg glass-panel p-6 rounded-xl border border-slate-800 relative max-h-[90vh] overflow-y-auto">
          <button 
            onClick={() => setShowJobModal(false)} 
            className="absolute top-4 right-4 text-slate-500 hover:text-slate-355"
          >
            <X className="w-4 h-4" />
          </button>
          
          <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4 font-extrabold">Trigger Background Job</h3>
          <form onSubmit={handleCreateJob} className="space-y-4">
            
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-slate-400 text-xs font-semibold mb-1">Target Queue</label>
                <select
                  value={jobQueueId}
                  onChange={e => setJobQueueId(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-2 text-xs text-slate-300 focus:outline-none"
                >
                  {queues.map(q => (
                    <option key={q.id} value={q.id}>{q.name} (P:{q.priority})</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-slate-400 text-xs font-semibold mb-1">Executor Type</label>
                <select
                  value={jobTypeName}
                  onChange={e => setJobTypeName(e.target.value)}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-2 text-xs text-slate-300 focus:outline-none"
                >
                  <option value="http_request">http_request</option>
                  <option value="computation">computation</option>
                  <option value="email_simulation">email_simulation</option>
                  <option value="db_query">db_query</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-slate-400 text-xs font-semibold mb-1">Priority Offset</label>
                <input
                  type="number"
                  value={jobPriority}
                  onChange={e => setJobPriority(Number(e.target.value))}
                  className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-slate-400 text-xs font-semibold mb-1">Delay Execution (seconds)</label>
                <input
                  type="number"
                  min={0}
                  value={jobDelaySec}
                  onChange={e => setJobDelaySec(Number(e.target.value))}
                  placeholder="0 (Immediate)"
                  className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Workflow Dependency: Parent Job ID (Optional)</label>
              <input
                type="text"
                value={jobParentId}
                onChange={e => setJobParentId(e.target.value)}
                placeholder="UUID of a job that must complete first"
                className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none placeholder-slate-700"
              />
            </div>

            {/* Dynamic Executor Configurations */}
            <div className="border-t border-slate-800/80 pt-4 space-y-4">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">Payload configurations</span>
              
              {jobTypeName === 'http_request' && (
                <>
                  <div>
                    <label className="block text-slate-400 text-xs font-semibold mb-1">Target URL</label>
                    <input
                      type="url"
                      required
                      value={httpUrl}
                      onChange={e => setHttpUrl(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-4">
                    <div>
                      <label className="block text-slate-400 text-[10px] font-semibold mb-1">Method</label>
                      <select
                        value={httpMethod}
                        onChange={e => setHttpMethod(e.target.value)}
                        className="w-full bg-slate-900 border border-slate-800 rounded px-2.5 py-1.5 text-xs text-slate-300 focus:outline-none"
                      >
                        <option value="GET">GET</option>
                        <option value="POST">POST</option>
                        <option value="PUT">PUT</option>
                      </select>
                    </div>
                    <div className="col-span-2">
                      <label className="block text-slate-400 text-[10px] font-semibold mb-1">Body JSON (Optional)</label>
                      <input
                        type="text"
                        value={httpBody}
                        onChange={e => setHttpBody(e.target.value)}
                        className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-1.5 text-xs text-white focus:outline-none"
                      />
                    </div>
                  </div>
                </>
              )}

              {jobTypeName === 'computation' && (
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-slate-400 text-xs font-semibold mb-1">Iterations</label>
                    <input
                      type="number"
                      required
                      min={1}
                      value={compIter}
                      onChange={e => setCompIter(Number(e.target.value))}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-slate-400 text-xs font-semibold mb-1">Iteration Sleep (ms)</label>
                    <input
                      type="number"
                      required
                      min={0}
                      value={compSleep}
                      onChange={e => setCompSleep(Number(e.target.value))}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                    />
                  </div>
                </div>
              )}

              {jobTypeName === 'email_simulation' && (
                <>
                  <div>
                    <label className="block text-slate-400 text-xs font-semibold mb-1">Recipient Email</label>
                    <input
                      type="email"
                      required
                      value={emailTo}
                      onChange={e => setEmailTo(e.target.value)}
                      className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                    />
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-slate-400 text-xs font-semibold mb-1">Email Subject</label>
                      <input
                        type="text"
                        required
                        value={emailSubject}
                        onChange={e => setEmailSubject(e.target.value)}
                        className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-slate-400 text-xs font-semibold mb-1">Failure Inject Rate (0.0 - 1.0)</label>
                      <input
                        type="number"
                        min={0.0}
                        max={1.0}
                        step={0.1}
                        value={emailFailRate}
                        onChange={e => setEmailFailRate(Number(e.target.value))}
                        className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none"
                      />
                    </div>
                  </div>
                </>
              )}

              {jobTypeName === 'db_query' && (
                <div>
                  <label className="block text-slate-400 text-xs font-semibold mb-1">Simulated Query SQL</label>
                  <input
                    type="text"
                    disabled
                    value="SELECT COUNT(*) FROM analytics_events WHERE type = 'api_call';"
                    className="w-full bg-slate-900/50 border border-slate-800 rounded px-3 py-2 text-xs text-slate-400"
                  />
                </div>
              )}
            </div>

            <button
              type="submit"
              className="w-full py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg"
            >
              Enqueue Job
            </button>
          </form>
        </div>
      </div>
    );
  }

  // DRAWER MODAL: INDIVIDUAL JOB LOGS & EXECUTIONS
  function renderJobDrawer() {
    if (!selectedJobDetails) return null;
    
    return (
      <div className="fixed inset-0 bg-slate-950/70 backdrop-blur-sm flex justify-end z-40">
        
        {/* Click outside to close */}
        <div className="flex-1" onClick={() => setShowJobDrawer(false)}></div>
        
        {/* Sidebar Drawer Panel */}
        <div className="w-full max-w-2xl bg-slate-900 border-l border-slate-800 h-full shadow-2xl flex flex-col z-50">
          
          {/* Drawer Header */}
          <div className="p-6 border-b border-slate-800 flex items-center justify-between">
            <div>
              <h3 className="font-extrabold text-sm text-white flex items-center gap-2">
                {selectedJobDetails.name}
                {getStatusBadge(selectedJobDetails.status)}
              </h3>
              <span className="text-[10px] text-slate-500 font-mono mt-1 block">{selectedJobDetails.id}</span>
            </div>
            
            <button 
              onClick={() => setShowJobDrawer(false)}
              className="p-1.5 bg-slate-800 hover:bg-slate-750 text-slate-400 hover:text-slate-200 rounded-lg transition-colors"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* Drawer Body scroll area */}
          <div className="flex-1 overflow-y-auto p-6 space-y-6">
            
            {/* Payloads */}
            <div className="space-y-2">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">Job Payload Parameters</span>
              <pre className="p-4 bg-slate-950 border border-slate-850 rounded-lg text-[11px] font-mono text-slate-300 overflow-x-auto">
                {JSON.stringify(selectedJobDetails.payload, null, 2)}
              </pre>
            </div>

            {/* Run details */}
            <div className="grid grid-cols-2 gap-4 text-xs">
              <div className="p-3 bg-slate-950/40 rounded-lg border border-slate-850">
                <span className="text-slate-500 text-[10px] uppercase font-bold block">Run At</span>
                <span className="text-slate-200 font-semibold mt-1 block">{new Date(selectedJobDetails.run_at).toLocaleString()}</span>
              </div>
              <div className="p-3 bg-slate-950/40 rounded-lg border border-slate-850">
                <span className="text-slate-500 text-[10px] uppercase font-bold block">Retries Limit</span>
                <span className="text-slate-200 font-semibold mt-1 block">{selectedJobDetails.retry_count} / {selectedJobDetails.max_retries} attempts</span>
              </div>
            </div>

            {/* Executions History logs */}
            <div className="space-y-4">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider block">Worker Executions History</span>
              
              <div className="space-y-2">
                {selectedJobDetails.executions?.map((ex: any) => (
                  <div key={ex.id} className="p-4 bg-slate-950 border border-slate-850 rounded-lg space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-bold text-slate-300">{ex.worker_id || 'System Event'}</span>
                      <span className={`px-2 py-0.5 rounded text-[9px] font-bold ${ex.status === 'completed' ? 'bg-green-950 border border-green-900 text-green-400' : 'bg-red-950 border border-red-900 text-red-400'}`}>
                        {ex.status.toUpperCase()}
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-2 text-[10px] text-slate-500">
                      <span>Started: <strong className="text-slate-400">{new Date(ex.started_at).toLocaleTimeString()}</strong></span>
                      <span>Duration: <strong className="text-slate-400">{ex.duration_ms || 0} ms</strong></span>
                    </div>

                    {ex.error_message && (
                      <div className="border-t border-slate-900/60 pt-2 space-y-1">
                        <span className="text-[9px] text-red-400 font-extrabold uppercase tracking-wide block">Exception Error</span>
                        <p className="text-[11px] text-red-300 font-mono bg-red-950/30 p-2 rounded border border-red-900/20 whitespace-pre-wrap">{ex.error_message}</p>
                      </div>
                    )}
                  </div>
                ))}
                {(!selectedJobDetails.executions || selectedJobDetails.executions.length === 0) && (
                  <p className="text-slate-500 text-xs">No execution runs logged yet.</p>
                )}
              </div>
            </div>

            {/* Live Logs Terminal */}
            <div className="space-y-3 flex flex-col h-72">
              <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider flex items-center gap-1">
                <Terminal className="w-3.5 h-3.5 text-blue-500" /> Log Console Output
              </span>
              
              <div className="flex-1 bg-black p-4 rounded-lg font-mono text-[10px] overflow-y-auto space-y-1.5 border border-slate-850">
                {drawerLogs.map((log: any) => (
                  <div key={log.id} className="flex gap-2">
                    <span className="text-slate-600 select-none">[{new Date(log.timestamp).toLocaleTimeString()}]</span>
                    <span className={log.log_level === 'ERROR' ? 'text-red-400 font-bold' : log.log_level === 'WARNING' ? 'text-yellow-400' : 'text-slate-400'}>
                      [{log.log_level}]
                    </span>
                    <span className="text-slate-200">{log.message}</span>
                  </div>
                ))}
                {drawerLogs.length === 0 && (
                  <span className="text-slate-600">Waiting for job logs...</span>
                )}
              </div>
            </div>

          </div>

        </div>
      </div>
    );
  }

  // VIEW TAB: BATCHES
  function renderBatchesTab() {
    return (
      <div className="space-y-6">
        <div className="flex flex-col md:flex-row items-center justify-between gap-4 bg-slate-900/30 p-4 rounded-xl border border-slate-850">
          <div>
            <h3 className="text-base font-extrabold text-white flex items-center gap-2">
              <Briefcase className="w-5 h-5 text-blue-500" /> Batch Orchestration
            </h3>
            <p className="text-slate-400 text-xs mt-1">Manage bulk jobs running transactionally as a single unit.</p>
          </div>
          <button
            onClick={() => {
              if (queues.length === 0) {
                alert('Please create at least one queue before creating a batch.');
                return;
              }
              setNewBatchName('');
              setNewBatchJobs([{ queue_id: queues[0].id, name: 'http_request', payload: { url: 'https://httpbin.org/post', method: 'POST', body: {} }, priority: 0 }]);
              setShowBatchModal(true);
            }}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg flex items-center gap-1.5 transition-colors"
          >
            <Plus className="w-4 h-4" /> Trigger New Batch
          </button>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Batches List */}
          <div className="glass-panel p-6 rounded-xl border border-slate-800 lg:col-span-2 space-y-4">
            <h4 className="text-sm font-bold text-white uppercase tracking-wider font-extrabold">Project Batches</h4>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-500 font-bold uppercase text-[10px] tracking-wider">
                    <th className="pb-3">Batch Name / ID</th>
                    <th className="pb-3">Status</th>
                    <th className="pb-3">Created At</th>
                    <th className="pb-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/40">
                  {batches.map(b => (
                    <tr 
                      key={b.id} 
                      className={`hover:bg-slate-900/10 cursor-pointer group ${selectedBatchDetails?.id === b.id ? 'bg-slate-900/30' : ''}`}
                      onClick={() => fetchBatchDetails(b.id)}
                    >
                      <td className="py-4">
                        <div className="font-bold text-slate-200 group-hover:text-blue-400 transition-colors">
                          {b.name}
                        </div>
                        <span className="text-[10px] text-slate-500 font-mono block">{b.id}</span>
                      </td>
                      <td className="py-4">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${b.status === 'completed' ? 'bg-green-950 border border-green-900 text-green-400' : b.status === 'running' ? 'bg-amber-950 border border-amber-900 text-amber-400 animate-pulse' : b.status === 'failed' ? 'bg-red-950 border border-red-900 text-red-400' : 'bg-slate-800 border border-slate-700 text-slate-400'}`}>
                          {b.status.toUpperCase()}
                        </span>
                      </td>
                      <td className="py-4 text-slate-400 font-mono">
                        {new Date(b.created_at).toLocaleString()}
                      </td>
                      <td className="py-4 text-right" onClick={e => e.stopPropagation()}>
                        {b.status === 'running' && (
                          <button
                            onClick={() => handleCancelBatch(b.id)}
                            className="px-2 py-1 bg-red-950/20 border border-red-900 text-red-400 hover:bg-red-950/40 rounded text-[10px] font-bold transition-colors"
                          >
                            Cancel
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                  {batches.length === 0 && (
                    <tr>
                      <td colSpan={4} className="py-8 text-center text-slate-500 font-medium">
                        No batch jobs found. Click 'Trigger New Batch' to start one.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Batch Details Sidebar Panel */}
          <div className="glass-panel p-6 rounded-xl border border-slate-800 space-y-4">
            <h4 className="text-sm font-bold text-white uppercase tracking-wider font-extrabold">Batch Details</h4>
            {selectedBatchDetails ? (
              <div className="space-y-4 text-xs">
                <div>
                  <span className="text-slate-500 text-[10px] uppercase font-bold block">Batch Name</span>
                  <span className="text-slate-200 font-bold mt-0.5 block">{selectedBatchDetails.name}</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-center">
                  <div className="p-2 bg-slate-950/40 rounded border border-slate-850">
                    <span className="text-slate-500 text-[9px] uppercase font-bold block">Total Jobs</span>
                    <span className="text-sm font-black text-slate-200 mt-0.5 block">{selectedBatchDetails.total_jobs}</span>
                  </div>
                  <div className="p-2 bg-slate-950/40 rounded border border-slate-850">
                    <span className="text-slate-500 text-[9px] uppercase font-bold block">Completed</span>
                    <span className="text-sm font-black text-green-400 mt-0.5 block">{selectedBatchDetails.completed_jobs}</span>
                  </div>
                  <div className="p-2 bg-slate-950/40 rounded border border-slate-850">
                    <span className="text-slate-500 text-[9px] uppercase font-bold block">Running</span>
                    <span className="text-sm font-black text-amber-400 mt-0.5 block">{selectedBatchDetails.running_jobs}</span>
                  </div>
                  <div className="p-2 bg-slate-950/40 rounded border border-slate-850">
                    <span className="text-slate-500 text-[9px] uppercase font-bold block">Failed</span>
                    <span className="text-sm font-black text-red-400 mt-0.5 block">{selectedBatchDetails.failed_jobs}</span>
                  </div>
                </div>

                <div className="space-y-2 border-t border-slate-800 pt-3">
                  <span className="text-slate-500 text-[10px] uppercase font-bold block">Constituent Jobs</span>
                  <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                    {selectedBatchDetails.jobs.map((job: any) => (
                      <div key={job.id} className="p-2 bg-slate-900 border border-slate-850 rounded flex justify-between items-center">
                        <div>
                          <span className="font-bold text-slate-300 block">{job.name}</span>
                          <span className="text-[9px] text-slate-500 font-mono block">{job.id.slice(0,8)}...</span>
                        </div>
                        {getStatusBadge(job.status)}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-slate-500 text-xs">Select a batch from the list to view stats and constituent jobs.</p>
            )}
          </div>
        </div>
      </div>
    );
  }

  // FETCH BATCH DETAILS
  const fetchBatchDetails = async (batchId: string) => {
    try {
      const res = await api.get(`/batches/${batchId}`);
      setSelectedBatchDetails(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  // HANDLE CANCEL BATCH
  const handleCancelBatch = async (batchId: string) => {
    if (!confirm('Are you sure you want to cancel all queued/pending jobs in this batch?')) return;
    try {
      await api.post(`/batches/${batchId}/cancel`);
      fetchProjectDataSilent();
      if (selectedBatchDetails?.id === batchId) {
        fetchBatchDetails(batchId);
      }
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to cancel batch');
    }
  };

  // HANDLE CREATE BATCH
  const handleCreateBatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentProject || !newBatchName.trim()) return;

    try {
      await api.post(`/projects/${currentProject.id}/batches`, {
        name: newBatchName,
        jobs: newBatchJobs
      });
      setShowBatchModal(false);
      setNewBatchName('');
      fetchProjectDataSilent();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Failed to trigger batch jobs');
    }
  };

  // RENDER BATCH MODAL
  function renderBatchModal() {
    return (
      <div className="fixed inset-0 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center z-50 p-4">
        <div className="w-full max-w-lg glass-panel p-6 rounded-xl border border-slate-800 relative max-h-[90vh] overflow-y-auto">
          <button 
            onClick={() => setShowBatchModal(false)} 
            className="absolute top-4 right-4 text-slate-500 hover:text-slate-355"
          >
            <X className="w-4 h-4" />
          </button>
          
          <h3 className="text-sm font-bold text-white uppercase tracking-wider mb-4 font-extrabold">Trigger Transactional Batch</h3>
          
          <form onSubmit={handleCreateBatch} className="space-y-4">
            <div>
              <label className="block text-slate-400 text-xs font-semibold mb-1">Batch Group Name</label>
              <input
                type="text"
                required
                value={newBatchName}
                onChange={e => setNewBatchName(e.target.value)}
                placeholder="Nightly Sync Batch"
                className="w-full bg-slate-900 border border-slate-800 rounded px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500 placeholder-slate-700"
              />
            </div>

            <div className="space-y-3">
              <div className="flex justify-between items-center border-t border-slate-800 pt-3">
                <span className="text-[10px] font-bold text-slate-500 uppercase tracking-wider">Jobs In Batch ({newBatchJobs.length})</span>
                <button
                  type="button"
                  onClick={() => setNewBatchJobs(prev => [...prev, { queue_id: queues[0].id, name: 'http_request', payload: { url: 'https://httpbin.org/post', method: 'POST', body: {} }, priority: 0 }])}
                  className="text-xs text-blue-400 hover:text-blue-300 font-bold flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" /> Add Job
                </button>
              </div>

              <div className="space-y-3 max-h-60 overflow-y-auto pr-1">
                {newBatchJobs.map((job, idx) => (
                  <div key={idx} className="p-3 bg-slate-900 border border-slate-855 rounded-lg space-y-2 relative">
                    {newBatchJobs.length > 1 && (
                      <button
                        type="button"
                        onClick={() => setNewBatchJobs(prev => prev.filter((_, i) => i !== idx))}
                        className="absolute top-2 right-2 text-slate-500 hover:text-red-400"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                    
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <label className="block text-slate-400 text-[10px] font-semibold mb-1">Queue</label>
                        <select
                          value={job.queue_id}
                          onChange={e => {
                            const val = e.target.value;
                            setNewBatchJobs(prev => prev.map((j, i) => i === idx ? { ...j, queue_id: val } : j));
                          }}
                          className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-[10px] text-slate-300"
                        >
                          {queues.map(q => (
                            <option key={q.id} value={q.id}>{q.name}</option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-slate-400 text-[10px] font-semibold mb-1">Executor</label>
                        <select
                          value={job.name}
                          onChange={e => {
                            const val = e.target.value;
                            let payload = {};
                            if (val === 'http_request') payload = { url: 'https://httpbin.org/post', method: 'POST', body: {} };
                            else if (val === 'computation') payload = { iterations: 10, sleep_ms: 100 };
                            else if (val === 'email_simulation') payload = { to_email: 'test@corp.com', subject: 'batch msg' };
                            
                            setNewBatchJobs(prev => prev.map((j, i) => i === idx ? { ...j, name: val, payload } : j));
                          }}
                          className="w-full bg-slate-950 border border-slate-800 rounded px-2 py-1 text-[10px] text-slate-300"
                        >
                          <option value="http_request">http_request</option>
                          <option value="computation">computation</option>
                          <option value="email_simulation">email_simulation</option>
                        </select>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <button
              type="submit"
              className="w-full py-2.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-bold rounded-lg mt-4"
            >
              Enqueue Batch
            </button>
          </form>
        </div>
      </div>
    );
  }

  // RENDER JOB LOGS AND EXECUTIONS
}
