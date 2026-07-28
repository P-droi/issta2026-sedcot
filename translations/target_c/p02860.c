#include<stdio.h>
int main()
{
    int n,i,r=1;
    char s[100];
    scanf("%d%s",&n,&s);

    if(n%2)
    {
        r=0;
    }
    else{
        for(i=0;i<n/2;i++){
            r*=s[i]==s[n/2+i];
        }
    }
    printf(r?"Yes":"No");
    return 0;
}
