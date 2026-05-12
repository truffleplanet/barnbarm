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

                // Build the RunPod-hosted ai-worker image and push to Docker Hub.
                // No auto-deploy on push — RunPod Pod pulls `:latest` on restart,
                // which is triggered manually from the RunPod console after this
                // job is green. The Pod has no Jenkins agent so we don't try to
                // SSH into RunPod from here.
                stage('CD - Build & Push (ai-worker)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            usernamePassword(
                                credentialsId: 'dockerhub-credentials',
                                usernameVariable: 'DH_USER',
                                passwordVariable: 'DH_PASS'
                            ),
                            string(credentialsId: 'hf-token', variable: 'HF_TOKEN'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                git pull origin develop

                                IMAGE=$DH_USER/bareun-ai-worker
                                echo "$DH_PASS" | docker login -u "$DH_USER" --password-stdin
                                docker build \
                                    --build-arg HF_TOKEN="$HF_TOKEN" \
                                    -t "$IMAGE:$GIT_COMMIT" \
                                    -t "$IMAGE:latest" \
                                    -f BE/ai-worker/Dockerfile \
                                    .
                                docker push "$IMAGE:$GIT_COMMIT"
                                docker push "$IMAGE:latest"
                                docker logout
                            '''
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