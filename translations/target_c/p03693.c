

int main() {
    int r, g, b;
    scanf("%d %d %d",&r,&g,&b);
    printf("%s",(10*g+b)%4==0?"YES":"NO");
    return 0;
}