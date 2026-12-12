pipeline {
    agent any

    options {
        timestamps()
        disableConcurrentBuilds()
    }

    triggers {
        pollSCM('H/5 * * * *')
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build') {
            steps {
                sh 'touch .env'
                sh 'docker compose config --quiet'
                sh 'docker run --rm -v "$WORKSPACE:/workspace" -w /workspace python:3.12-slim python -m compileall -q backend frontend'
            }
        }

        stage('Test') {
            steps {
                sh 'docker build --target test -t agente-backend-test "$WORKSPACE/backend"'
                sh 'docker run --rm -v "$WORKSPACE/test:/app/test:ro" -v "$WORKSPACE/backend/tests:/app/tests:ro" agente-backend-test pytest -q test tests'
            }
        }

        stage('Docker Build') {
            steps {
                sh 'docker compose build backend frontend'
            }
        }

        stage('Delivery') {
            when {
                expression {
                    def currentBranch = (env.BRANCH_NAME ?: env.GIT_BRANCH ?: '').trim()
                    currentBranch = currentBranch.replaceFirst('^refs/(heads|remotes)/', '')
                    currentBranch = currentBranch.replaceFirst('^origin/', '')
                    currentBranch = currentBranch.replaceFirst('^\\*/', '')
                    return currentBranch == 'develop'
                }
            }
            steps {
                script {
                    def deployBranch = (env.DEPLOY_BRANCH ?: 'develop').trim()
                    def deployPath = (env.DEPLOY_PATH ?: '/opt/amershop-agente').trim()
                    def deployUser = (env.DEPLOY_USER ?: '').trim()
                    def deployHost = (env.DEPLOY_HOST ?: '').trim()
                    if (!(deployBranch ==~ /[A-Za-z0-9._\/-]+/)) {
                        error('DEPLOY_BRANCH contiene caracteres no admitidos.')
                    }
                    if (!(deployPath ==~ /\/[A-Za-z0-9._\/-]+/)) {
                        error('DEPLOY_PATH debe ser una ruta absoluta simple.')
                    }
                    if (!deployUser || !deployHost) {
                        error('Debes configurar DEPLOY_USER y DEPLOY_HOST en Jenkins.')
                    }
                    withCredentials([file(credentialsId: 'vps-known-hosts', variable: 'SSH_KNOWN_HOSTS')]) {
                        sshagent(credentials: ['vps-deploy-key']) {
                            withEnv([
                                "DEPLOY_BRANCH_SAFE=${deployBranch}",
                                "DEPLOY_PATH_SAFE=${deployPath}",
                                "DEPLOY_USER_SAFE=${deployUser}",
                                "DEPLOY_HOST_SAFE=${deployHost}",
                            ]) {
                                sh '''
                                    install -d -m 700 "$HOME/.ssh"
                                    install -m 600 "$SSH_KNOWN_HOSTS" "$HOME/.ssh/known_hosts"
                                    ssh -o BatchMode=yes -o StrictHostKeyChecking=yes "$DEPLOY_USER_SAFE@$DEPLOY_HOST_SAFE" \
                                      "cd '$DEPLOY_PATH_SAFE' && \
                                       git fetch origin '$DEPLOY_BRANCH_SAFE' && \
                                       git checkout -B '$DEPLOY_BRANCH_SAFE' 'origin/$DEPLOY_BRANCH_SAFE' && \
                                       python3 backend/scripts/migrate_vps_model.py && \
                                       docker compose up -d --build && \
                                       docker compose ps --status running"
                                '''
                            }
                        }
                    }
                }
            }
        }
    }

    post {
        always {
            sh 'rm -f .env'
        }
    }
}
