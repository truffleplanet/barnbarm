pipeline {
    agent none

    options {
        gitLabConnection('gitlab')
    }

    stages {

        stage('Debug') {
                    agent { label 'ec2-agent' }
                    steps {
                        updateGitlabCommitStatus name: 'jenkins', state: 'pending'
                        sh '''
                            echo "GIT_BRANCH=$GIT_BRANCH"
                            echo "gitlabSourceBranch=$gitlabSourceBranch"
                        '''
              }
        }

        // MR 생성/업데이트 또는 develop push 시 빌드 (CI)
        stage('CI - Build') {
            agent { label 'ec2-agent' }
            when {
                anyOf {
                    changeRequest()
                    expression { env.gitlabSourceBranch == 'develop' }
                    triggeredBy 'UserIdCause'
                }
                beforeAgent true
            }
            steps {
                withCredentials([file(credentialsId: 'deploy_env_main_api', variable: 'ENV_FILE')]) {
                    sh '''
                        cd /home/ubuntu/jenkins/workspace/barnbarm_pipeline
                        rm -f Infra/main_api/.env
                        cp $ENV_FILE Infra/main_api/.env
                        sed -i 's/\\r$//' Infra/main_api/.env
                        cd Infra/main_api
                        docker compose build
                    '''
                }
            }
            post {
                always {
                    sh 'rm -f /home/ubuntu/jenkins/workspace/barnbarm_pipeline/Infra/main_api/.env'
                }
            }
        }

        // develop push/merge 시 배포 (CD)
        stage('CD - Deploy') {
            when {
                anyOf {
                    expression { env.gitlabSourceBranch == 'develop' }
                    triggeredBy 'UserIdCause'
                }
                beforeAgent true
            }
            parallel {
                stage('CD - Deploy (Main API)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_main_api', variable: 'ENV_FILE'),
                            file(credentialsId: 'nginx_htpasswd', variable: 'HTPASSWD_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                git pull origin develop
                                rm -f Infra/main_api/.env
                                cp $ENV_FILE Infra/main_api/.env
                                sed -i 's/\\r$//' Infra/main_api/.env
                                rm -f Infra/main_api/nginx/.htpasswd
                                cp $HTPASSWD_FILE Infra/main_api/nginx/.htpasswd
                                chmod 644 Infra/main_api/nginx/.htpasswd
                                cd Infra/main_api
                                docker compose up -d --build --force-recreate
                            '''
                        }
                    }
                    post {
                        always {
                            sh '''
                                rm -f /home/ubuntu/deploy/S14P31A302/Infra/main_api/.env
                                rm -f /home/ubuntu/deploy/S14P31A302/Infra/main_api/nginx/.htpasswd
                            '''
                        }
                    }
                }
                stage('CD - Deploy (Kafka)') {
                    agent { label 'gcp-kafka-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_kafka', variable: 'ENV_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/kafka/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                git pull origin develop
                                rm -f Infra/kafka/.env
                                cp $ENV_FILE Infra/kafka/.env
                                sed -i 's/\\r$//' Infra/kafka/.env
                                cd Infra/kafka
                                docker compose up -d --build --force-recreate
                            '''
                        }
                    }
                    post {
                        always {
                            sh 'rm -f /home/kafka/S14P31A302/Infra/kafka/.env'
                        }
                    }
                }

                stage('CD - Deploy (Monitoring)') {
                    agent { label 'gcp-monitoring-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_monitoring', variable: 'ENV_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/monitoring/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                git pull origin develop
                                rm -f Infra/monitoring/.env
                                cp $ENV_FILE Infra/monitoring/.env
                                sed -i 's/\\r$//' Infra/monitoring/.env
                                cd Infra/monitoring
                                docker compose up -d --force-recreate
                            '''
                        }
                    }
                    post {
                        always {
                            sh 'rm -f /home/monitoring/S14P31A302/Infra/monitoring/.env'
                        }
                    }
                }

                // Build the RunPod-hosted ai-worker image, push to Docker Hub,
                // then call Infra/runpod/deploy.py via RunPod SDK to rotate
                // the Pod (idempotent: no-op if image tag unchanged, otherwise
                // stop + terminate + create new). The Pod itself has no Jenkins
                // agent — everything happens from this ec2-agent.
                //
                // Credential convention follows main_api / kafka / monitoring
                // stages: one `deploy_env_*` file credential per service holds
                // the .env. Docker Hub stays as a separate usernamePassword
                // because Jenkins has first-class handling for that type.
                stage('CD - Build & Deploy (ai-worker)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env_ai_worker', variable: 'ENV_FILE'),
                            usernamePassword(
                                credentialsId: 'dockerhub-credentials',
                                usernameVariable: 'DH_USER',
                                passwordVariable: 'DH_PASS'
                            ),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                git pull origin develop

                                # ENV_FILE supplies HF_TOKEN, RUNPOD_API_KEY,
                                # KAFKA_BOOTSTRAP_SERVERS, plus any Pod tuning
                                # knobs documented in Infra/runpod/.env.example.
                                # `set -a` exports every assignment to the
                                # subshells below (docker build / python).
                                set -a
                                . "$ENV_FILE"
                                set +a

                                IMAGE=$DH_USER/bareun-ai-worker
                                IMAGE_TAG=$IMAGE:$GIT_COMMIT

                                # ---- build + push ----
                                echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                                docker build \
                                    --build-arg HF_TOKEN="$HF_TOKEN" \
                                    -t "$IMAGE_TAG" \
                                    -t "$IMAGE:latest" \
                                    -f BE/ai-worker/Dockerfile \
                                    .
                                docker push "$IMAGE_TAG"
                                docker push "$IMAGE:latest"
                                docker logout

                                # ---- rotate RunPod Pod via SDK ----
                                # `--respect-hours`로 운영 시간(KST 9~19) 외에
                                # Pod이 없으면 생성 건너뜀. 다음 아침 cron이
                                # control.sh start로 :latest를 받아 띄움.
                                # 이미 Pod이 떠 있으면 hours 무관하게 rotate.
                                cd Infra/runpod
                                python3 -m venv .venv
                                . .venv/bin/activate
                                pip install --quiet runpod
                                python deploy.py create \
                                    --image "$IMAGE_TAG" \
                                    --respect-hours
                            '''
                        }
                    }
                    post {
                        always {
                            sh 'rm -f /tmp/ai_worker_env'
                        }
                    }
                }
            }
        }
    }

    post {
        success {
            node('ec2-agent') {
                updateGitlabCommitStatus name: 'jenkins', state: 'success'
                echo '✅ 빌드 성공!'
            }
        }
        failure {
            node('ec2-agent') {
                updateGitlabCommitStatus name: 'jenkins', state: 'failed'
                echo '❌ 빌드 실패'
            }
        }
        aborted {
            node('ec2-agent') {
                updateGitlabCommitStatus name: 'jenkins', state: 'canceled'
            }
        }
    }
}