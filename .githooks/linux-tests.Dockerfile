# Linux test image for the pre-push hook: CI's install and test commands on a
# case-sensitive filesystem. Build context: titan-ultima/constraints.
# The commit under test arrives as a tar on stdin, so nothing git-ignored or
# uncommitted can leak in.
ARG PYTHON=3.10
FROM python:${PYTHON}-slim
ENV PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1 \
    CI=true GITHUB_ACTIONS=true
COPY ci.txt /ci.txt
# Preinstalled so that the install below, which is CI's, has little to fetch.
RUN pip install --no-cache-dir -r /ci.txt
ENV PIP_CONSTRAINT=/work/titan-ultima/constraints/ci.txt \
    PIP_BUILD_CONSTRAINT=/work/titan-ultima/constraints/ci.txt
WORKDIR /work
CMD tar -x \
    && cd titan-ultima \
    && pip install -q -e ".[glb,test]" \
    && python -m pytest -q -p no:cacheprovider -n 6 --dist worksteal
