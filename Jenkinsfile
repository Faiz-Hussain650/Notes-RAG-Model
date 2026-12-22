pipeline {
    agent any

    environment {
        AWS_REGION     = 'ap-south-1'
        ECR_REPOSITORY = 'rag_codebase'
    }

    stages {
        stage('Checkout Code') {
            steps {
                checkout scm
            }
        }

        stage('Prepare Image Details') {
            steps {
                script {
                    env.AWS_ACCOUNT_ID = sh(
                        script: 'aws sts get-caller-identity --query Account --output text',
                        returnStdout: true
                    ).trim()

                    env.ECR_REGISTRY =
                        "${env.AWS_ACCOUNT_ID}.dkr.ecr.${env.AWS_REGION}.amazonaws.com"

                    env.IMAGE_TAG = sh(
                        script: 'git rev-parse --short HEAD',
                        returnStdout: true
                    ).trim()
                }
            }
        }

        stage('Login to ECR') {
            steps {
                sh '''
                    aws ecr get-login-password --region "$AWS_REGION" |
                    docker login --username AWS --password-stdin "$ECR_REGISTRY"
                '''
            }
        }

        // The tag prefixes have to match infra/backend/task_def.tf, ECS pulls the -latest ones.
        // The frontend is not here because it goes to Cloudflare Pages.
        stage('Build and Push') {
            steps {
                sh '''
                    IMAGE="$ECR_REGISTRY/$ECR_REPOSITORY"

                    docker build --platform linux/amd64 -t "$IMAGE:backend-$IMAGE_TAG" -t "$IMAGE:backend-latest" ./backend
                    docker build --platform linux/amd64 -t "$IMAGE:ai-$IMAGE_TAG" -t "$IMAGE:ai-latest" .

                    for tag in "backend-$IMAGE_TAG" backend-latest "ai-$IMAGE_TAG" ai-latest; do
                        docker push "$IMAGE:$tag"
                    done
                '''
            }
        }
    }

    post {
        success {
            echo 'All application images were pushed to ECR.'
        }
        failure {
            echo 'Pipeline failed. Check the stage logs.'
        }
        always {
            sh 'docker logout "$ECR_REGISTRY" || true'
        }
    }
}
