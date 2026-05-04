pipeline {
    agent none

    stages {
        // MR 생성/업데이트 시 빌드 (CI)
        stage('CI - Build') {
            when {
                anyOf {
                    changeRequest()
                    triggeredBy 'UserIdCause'
                }
            }
            parallel {
                stage('CI - Build (Main API)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([file(credentialsId: 'deploy_env', variable: 'ENV_FILE')]) {
                            sh '''
                                cd /home/ubuntu/jenkins/workspace/barnbarm_pipeline
                                cp $ENV_FILE Infra/main_api/.env
                                cd Infra/main_api
                                docker compose build
                                rm -f .env
                            '''
                        }
                    }
                }
                stage('CI - Build (Kafka)') {
                    agent { label 'gcp-kafka-agent' }
                    steps {
                        withCredentials([file(credentialsId: 'deploy_env', variable: 'ENV_FILE')]) {
                            sh '''
                                cd /home/kafka/jenkins/workspace/barnbarm_pipeline
                                cp $ENV_FILE Infra/kafka/.env
                                cd Infra/kafka
                                docker compose build
                                rm -f .env
                            '''
                        }
                    }
                }
            }
        }

        // develop push/merge 시 배포 (CD)
        stage('CD - Deploy') {
            when {
                anyOf {
                    expression { env.GIT_BRANCH == 'origin/develop' }
                    triggeredBy 'UserIdCause'
                }
            }
            parallel {
                stage('CD - Deploy (Main API)') {
                    agent { label 'ec2-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env', variable: 'ENV_FILE'),
                            file(credentialsId: 'nginx_htpasswd', variable: 'HTPASSWD_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/ubuntu/deploy/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                git pull origin develop
                                rm -f Infra/main_api/.env
                                cp $ENV_FILE Infra/main_api/.env
                                rm -f Infra/main_api/nginx/.htpasswd
                                cp $HTPASSWD_FILE Infra/main_api/nginx/.htpasswd
                                cd Infra/main_api
                                docker compose up -d --build
                                rm -f .env
                            '''
                        }
                    }
                }
                stage('CD - Deploy (Kafka)') {
                    agent { label 'gcp-kafka-agent' }
                    steps {
                        withCredentials([
                            file(credentialsId: 'deploy_env', variable: 'ENV_FILE'),
                            string(credentialsId: 'gitlab-token-text', variable: 'GITLAB_TOKEN')
                        ]) {
                            sh '''
                                cd /home/kafka/S14P31A302
                                git remote set-url origin https://oauth2:$GITLAB_TOKEN@lab.ssafy.com/s14-final/S14P31A302.git
                                git pull origin develop
                                rm -f Infra/kafka/.env
                                cp $ENV_FILE Infra/kafka/.env
                                cd Infra/kafka
                                docker compose up -d --build
                                rm -f .env
                            '''
                        }
                    }
                }
            }
        }
    }

    post {
        success {
            echo '✅ 성공'
        }
        failure {
            echo '❌ 실패'
        }
    }
}